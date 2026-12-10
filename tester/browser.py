"""One disposable Chromium profile and one customer page per host run."""

import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


class Browser:
    async def start(self):
        self.engine = await async_playwright().start()
        self.runs = {}

    async def attach(self, run_id, url):
        profile = tempfile.TemporaryDirectory(prefix="plugin-tester-")
        context = None
        try:
            context = await self.engine.chromium.launch_persistent_context(
                profile.name,
                channel=os.getenv("PD_CHROME_CHANNEL", "chrome"),
                headless=os.getenv("PD_HEADED") != "1",
                args=["--remote-debugging-port=0"],
                viewport={"width": 1200, "height": 800},
            )
            origin = urlsplit(url).netloc

            async def local_request(route):
                parsed = urlsplit(route.request.url)
                if parsed.scheme == "http" and parsed.netloc == origin:
                    await route.continue_()
                else:
                    await route.abort()

            await context.route("**/*", local_request)
            page = context.pages[0]
            response = await page.goto(url)
            if not response or not response.ok or page.url != url:
                raise RuntimeError("Host run page failed to open at its assigned URL")
            port = (
                (Path(profile.name) / "DevToolsActivePort").read_text().splitlines()[0]
            )
            self.runs[run_id] = (page, context, profile)
            return page, f"http://127.0.0.1:{port}"
        except BaseException:
            if context:
                await context.close()
            profile.cleanup()
            raise

    async def close(self, run_id):
        _, context, profile = self.runs.pop(run_id)
        try:
            await context.close()
        finally:
            profile.cleanup()

    async def stop(self):
        for run_id in list(self.runs):
            await self.close(run_id)
        await self.engine.stop()
