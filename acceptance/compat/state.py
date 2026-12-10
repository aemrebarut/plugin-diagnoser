# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["aiohttp==3.14.5", "playwright==1.65.3"]
# ///
"""Exercise the extension lane's standalone run/widget selection prototype in Chromium."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile

from aiohttp import web
from playwright.async_api import async_playwright, expect


@asynccontextmanager
async def site(directory):
    app = web.Application()
    app.router.add_static("/", directory)
    runner = web.AppRunner(app)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        await runner.setup()
        try:
            await web.SockSite(runner, sock).start()
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            await runner.cleanup()


async def exercise(directory, output, channel, proof):
    async with site(directory) as origin:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel=channel)
            try:
                page = await browser.new_page()
                await page.goto(origin + "/index.html")
                widget = page.frame_locator("iframe")
                saved = widget.get_by_label("Saved selection", exact=True)
                selection = widget.get_by_label("Selection", exact=True)
                proof.update(browser=browser.version, widgetUrl=origin + "/widget.html", steps=[])
                async def read(step, expected, detached=None):
                    await expect(saved).to_have_text(expected or "None")
                    await expect(selection).to_have_value(expected or "")
                    if detached is not None and not detached.is_detached():
                        raise AssertionError("Prior frame still attached after " + step)
                    frame = page.frames[1]
                    sandbox = await page.locator("iframe").get_attribute("sandbox")
                    if len(page.frames) != 2 or frame.url != proof["widgetUrl"] or sandbox != "allow-scripts":
                        raise AssertionError("Unexpected widget document or sandbox")
                    proof["steps"].append({
                        "step": step, "run": await page.get_by_label("Run", exact=True).input_value(),
                        "widget": await page.get_by_label("Widget", exact=True).input_value(),
                        "visibleSelection": await saved.inner_text(), "priorFrameDetached":
                            None if detached is None else detached.is_detached(),
                    })
                async def save(value):
                    await selection.fill(value)
                    await widget.get_by_role("button", name="Save selection").click()
                    await read("save acknowledged", value)
                async def switch(axis, value, expected):
                    previous = page.frames[1]
                    await page.get_by_label(axis, exact=True).select_option(value)
                    await read("switch " + axis, expected, previous)

                first, second, third, fourth = ["fruit-" + secrets.token_hex(4) for _ in range(4)]
                await read("first mount", None)
                await save(first)
                await selection.fill("unsaved edit")
                previous = page.frames[1]
                await page.get_by_role("button", name="Remount widget").click()
                await read("remount after unsaved edit", first, previous)
                await page.screenshot(path=output / "remount.png")
                await switch("Run", "B", None)
                await save(second)
                await switch("Widget", "B", None)
                await save(third)
                await switch("Run", "A", None)
                await save(fourth)
                await switch("Widget", "A", first)
                await switch("Run", "B", second)
                await page.screenshot(path=output / "second-run.png")
                await switch("Widget", "B", third)
                await switch("Run", "A", fourth)
                # A new top-level document owns a new in-memory four-slot store.
                await page.reload()
                await read("reload document", None)
                await switch("Widget", "B", None)
                await switch("Run", "B", None)
                await switch("Widget", "A", None)
            finally:
                await browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, default=Path.cwd())
    parser.add_argument("--out", type=Path)
    parser.add_argument("--channel", default="chrome")
    args = parser.parse_args()
    directory = args.checkout / "host" / "extension_state"
    output = args.out or Path(tempfile.mkdtemp(prefix="pd-state-"))
    if args.out:
        output.mkdir(parents=True, exist_ok=False)
    print(f"Evidence: {output}", flush=True)
    proof = {"utc": datetime.now(timezone.utc).isoformat(),
             "commit": subprocess.check_output(["git", "-C", args.checkout, "rev-parse", "HEAD"], text=True).strip(),
             "fixtureSha256": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                               for name in ["index.html", "widget.html"]}}
    try:
        asyncio.run(exercise(directory, output, args.channel, proof))
        proof["result"] = "pass"
    except Exception as exc:
        proof.update(result="fail", error=str(exc))
    (output / "proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(proof.get("error", "All four slots and remount checks passed."))
    return int(proof["result"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
