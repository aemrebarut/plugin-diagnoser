"""One disposable Chromium profile and one customer page per host run."""

import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


_RESOURCE_DIRECTIVES = {
    "script": "script-src", "stylesheet": "style-src", "image": "img-src",
    "font": "font-src", "media": "media-src", "fetch": "connect-src",
    "preflight": "connect-src", "xhr": "connect-src", "eventsource": "connect-src", "ping": "connect-src",
}


def _widget_sources(csp):
    """Read the literal HTTP(S) sources emitted by the assigned host document."""
    sources = {}
    for directive in csp.split(";"):
        fields = directive.split()
        if fields:
            sources[fields[0]] = {item for item in fields[1:] if item.startswith(("http://", "https://"))}
    return sources


async def _guard_run(page, url):
    run_url = urlsplit(url)
    widget_path = run_url.path + "/widget"
    # Playwright's context.route can fulfill OPTIONS preflights internally.
    # Use Chromium's network protocol so requests (including preflights)
    # go to the origin and Chromium enforces the document CSP and CORS.
    session = await page.context.new_cdp_session(page)
    root = (await session.send("Page.getFrameTree"))["frameTree"]["frame"]["id"]
    widget_sources = {}

    def widget_document(parsed):
        return (parsed.scheme, parsed.netloc, parsed.path) == (run_url.scheme, run_url.netloc, widget_path)

    def remember_policy(event):
        if event["type"] != "Document":
            return
        document = event["response"]
        frame_id = event["frameId"]
        widget_sources.pop(frame_id, None)
        if widget_document(urlsplit(document["url"])):
            headers = {key.lower(): value for key, value in document["headers"].items()}
            widget_sources[frame_id] = _widget_sources(headers.get("content-security-policy", ""))

    async def local_request(event):
        request_url = event["request"]["url"]
        parsed = urlsplit(request_url)
        frame_id = event.get("frameId")
        kind = event["resourceType"]
        if kind == "Document":
            allowed = request_url == url if frame_id == root else widget_document(parsed)
        elif frame_id == root:
            allowed = (parsed.scheme == run_url.scheme and parsed.netloc == run_url.netloc and
                       (parsed.path.startswith(run_url.path + "/") or parsed.path.startswith("/static/")))
        else:
            origin = f"{parsed.scheme}://{parsed.netloc}"
            directive = _RESOURCE_DIRECTIVES.get(kind.lower())
            allowed = origin in widget_sources.get(frame_id, {}).get(directive, ())
        params = {"requestId": event["requestId"]}
        if allowed:
            await session.send("Fetch.continueRequest", params)
        else:
            await session.send("Fetch.failRequest", {**params, "errorReason": "Aborted"})

    session.on("Network.responseReceived", remember_policy)
    session.on("Page.frameDetached", lambda event: widget_sources.pop(event["frameId"], None))
    session.on("Fetch.requestPaused", local_request)
    await session.send("Page.enable")
    await session.send("Network.enable")
    await session.send("Fetch.enable", {"patterns": [{"urlPattern": "*"}]})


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
                service_workers="block",
                args=["--remote-debugging-port=0"],
                viewport={"width": 1200, "height": 800},
            )
            page = context.pages[0]
            await _guard_run(page, url)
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
