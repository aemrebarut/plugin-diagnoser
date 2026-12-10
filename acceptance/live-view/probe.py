# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["mcp==2.3.0", "playwright==1.65.3", "aiohttp==3.14.5", "openai==3.66.0", "pillow"]
# ///
"""Independent browser and MCP delivery check. All services and customer runs are disposable."""

import argparse
import asyncio
import base64
import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
from contextlib import AsyncExitStack
from importlib.metadata import version
from pathlib import Path

from aiohttp import ClientSession as Http
from aiohttp import web
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from PIL import Image, ImageChops, ImageStat
from playwright.async_api import async_playwright, expect

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MIME = "text/html;profile=mcp-app"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pixels(data):
    with Image.open(io.BytesIO(data)) as image:
        return image.size, digest(image.convert("RGBA").tobytes())


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def launch(stack, directory, name, port, args, env):
    log = stack.enter_context((directory / (name + ".log")).open("w+"))
    proc = await asyncio.create_subprocess_exec(
        sys.executable, *args, cwd=ROOT, env=env, stdout=log, stderr=log
    )

    async def stop():
        if proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 10)
            except TimeoutError:
                proc.kill()
                await proc.wait()

    stack.push_async_callback(stop)
    async with asyncio.timeout(25):
        while proc.returncode is None:
            try:
                _, writer = await asyncio.open_connection("127.0.0.1", port)
                writer.close()
                await writer.wait_closed()
                return
            except OSError:
                await asyncio.sleep(0.1)
    log.seek(0)
    raise RuntimeError(f"{name} did not start: {log.read()[-1500:]}")


class Loopback:
    """Serve the exact resources/read bytes. Audit every outer MCP request to the runner."""

    def __init__(self, service, http):
        self.service = service
        self.http = http
        self.html = None
        self.requests = []
        self.fail_status = False
        self.injected = 0

    async def handle(self, request):
        if request.path == "/viewer-host":
            return web.FileResponse(HERE / "bridge.html")
        if request.path == "/resource":
            return web.Response(
                body=self.html,
                content_type="text/html",
                headers={
                    "Content-Security-Policy": "sandbox allow-scripts; default-src 'none'; "
                    "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'"
                },
            )
        self.requests.append((request.method, request.path))
        if self.fail_status and request.method == "GET" and request.path.startswith("/runs/"):
            self.fail_status = False
            self.injected += 1
            return web.Response(status=503, text="Delivery test: temporary status outage")
        async with self.http.request(
            request.method,
            self.service + request.path_qs,
            data=await request.read(),
            headers={"Content-Type": request.content_type},
        ) as response:
            return web.Response(
                status=response.status,
                body=await response.read(),
                headers={"Content-Type": response.headers["Content-Type"]},
            )


def wire(result):
    return result.model_dump(mode="json", by_alias=True, exclude_none=True)


class WidgetCalls:
    def __init__(self, session, run_id):
        self.session = session
        self.run_id = run_id
        self.calls = []
        self.errors = []
        self.pending = 0
        self.max_pending = 0
        self.delay = False
        self.held = asyncio.Event()
        self.release = asyncio.Event()

    async def forward(self, source, params):
        self.pending += 1
        self.max_pending = max(self.max_pending, self.pending)
        try:
            require(source["frame"] == source["page"].main_frame, "viewer bypassed parent message bridge")
            require(
                params == {"name": "read_viewer_frame", "arguments": {"run_id": self.run_id}},
                "viewer requested a different run or a non-read tool",
            )
            reply = await self.session.call_tool(params["name"], params["arguments"])
            data = wire(reply)
            state = data.get("structuredContent") or {}
            frame = state.get("frame") or {}
            images = [item for item in data["content"] if item["type"] == "image"]
            if not data.get("isError"):
                require(state["runId"] == self.run_id, "snapshot returned another run")
                if images:
                    require(len(images) == 1 and images[0]["mimeType"] == "image/png", "expected one PNG")
                    require(
                        digest(base64.b64decode(images[0]["data"], validate=True)) == frame["sha256"],
                        "snapshot digest disagrees with its PNG bytes",
                    )
            self.calls.append(
                (state.get("status"), frame.get("source"), frame.get("sha256"), data.get("isError"))
            )
            if self.delay:
                self.delay = False
                self.held.set()
                await self.release.wait()
            return data
        except Exception as exc:
            self.errors.append(str(exc))
            raise
        finally:
            self.pending -= 1


def visible_pixels(screenshot, reference):
    # A sub-pixel layout offset or Chrome resampling can change edge pixels.
    # Compare the composited element as well as exact source pixels.
    with Image.open(io.BytesIO(screenshot)) as actual, Image.open(io.BytesIO(reference)) as source:
        scaled = source.convert("RGB").resize(actual.size, Image.Resampling.LANCZOS)
        diff = ImageChops.difference(actual.convert("RGB"), scaled)
        mean = sum(ImageStat.Stat(diff).mean) / 3
        require(mean < 3, f"visible image differs from runner (mean RGB error {mean:.2f}/255)")
        return {"size": list(actual.size), "pngSha256": digest(screenshot), "meanRgbError": round(mean, 3)}


async def matched(image, png):
    expected = pixels(png)
    async with asyncio.timeout(18):
        while True:
            if await image.is_visible():
                encoded = await image.evaluate("""img => img.complete && img.naturalWidth &&
                    img.currentSrc.startsWith('data:image/png;base64,') ? img.currentSrc.split(',')[1] : ''""")
                if encoded:
                    viewed = base64.b64decode(encoded, validate=True)
                    if pixels(viewed) == expected:
                        return {
                            "width": expected[0][0],
                            "height": expected[0][1],
                            "rgbaSha256": expected[1],
                            "runnerPngSha256": digest(png),
                            "viewerPngSha256": digest(viewed),
                            "onScreen": visible_pixels(await image.screenshot(), png),
                        }
            await asyncio.sleep(0.12)


async def review(session, loopback, shell_url, directory, engine, fail):
    await session.initialize()
    descriptors = {tool.name: tool for tool in (await session.list_tools()).tools}
    uri = descriptors["open_viewer"].meta["ui"]["resourceUri"]
    require(descriptors["open_viewer"].meta["openai/ui"]["entrypoints"] == [{"type": "thread"}], "missing thread entrypoint")
    renderers = [name for name,tool in descriptors.items()
                 if (tool.meta or {}).get("ui", {}).get("resourceUri") or (tool.meta or {}).get("openai/outputTemplate")]
    require(renderers == ["open_viewer"], f"Extra chat cards during one run: {renderers}")
    reader = descriptors["read_viewer_frame"]
    require(
        reader.meta["ui"]["visibility"] == ["app"] and reader.annotations.read_only_hint,
        "snapshot tool must be app-only and read-only",
    )
    listed = (await session.list_resources()).resources
    require(
        any(str(item.uri) == uri and item.mime_type == MIME for item in listed), "viewer resource not listed"
    )
    parts = (await session.read_resource(uri)).contents
    (part,) = [part for part in parts if str(part.uri) == uri and part.mime_type == MIME]
    loopback.html = part.text.encode()
    require(digest(loopback.html) in uri, "resource URI must identify the exact rendered bytes")
    open_args = {"scenario": "handoff", "request": "Verify the live viewer"}
    created = await session.call_tool("create_run", open_args)
    require(not created.is_error and created.structured_content, "creating a real handoff run failed")
    data = created.structured_content
    rid, nonce = data["runId"], data["nonce"]
    opened_live = await session.call_tool("open_viewer", {"run_id": rid})
    require(not opened_live.is_error, "viewer opener failed")
    observer = json.loads((directory / rid / "observer.json").read_text())
    require(observer["runId"] == rid, "CDP observer belongs to another run")
    runner = await engine.chromium.connect_over_cdp(observer["cdp"])
    (customer,) = [p for ctx in runner.contexts for p in ctx.pages if p.url == observer["url"]]
    composer = customer.get_by_test_id("composer")
    await expect(composer).to_be_visible()
    await expect(customer.locator("#run-id")).to_contain_text(rid)
    viewer = await engine.chromium.launch(channel="chrome", headless=True)
    bridge = WidgetCalls(session, rid)
    try:
        page = await viewer.new_page(viewport={"width": 1224, "height": 1100}, device_scale_factor=1)
        await page.expose_binding("reviewTool", bridge.forward)
        outbound = []
        page.on(
            "request",
            lambda req: outbound.append(req.url) if req.url.startswith(("https:", "http:")) else None,
        )
        await page.goto(shell_url + "/viewer-host")
        async with page.expect_response(lambda resp: resp.url == shell_url + "/resource") as future:
            await page.evaluate(
                "call => window.mountViewer(call)", {"args": {"run_id": rid}, "result": wire(opened_live)}
            )
        document = await future.value
        require(await document.body() == loopback.html, "mounted HTML differs from MCP resource")
        frame = page.frame_locator("iframe")
        image = frame.locator("#frame")
        await expect(frame.locator("#id")).to_have_text(rid)
        await expect(frame.locator("#checks li")).to_have_count(len(data["expectedChecks"]))
        await expect(frame.locator("#checks li").first).to_contain_text("Pending")
        before = await matched(image, await customer.screenshot())

        # Input targets only the viewer. The independent CDP connection observes the customer.
        await image.click()
        await page.keyboard.type("viewer-only")
        await page.keyboard.press("Enter")
        await expect(composer).to_have_value("")
        require(
            not await customer.locator('#messages [data-role="user"]').count(),
            "viewer sent a customer message",
        )

        # An actual browser edit while the customer run is still live. The official
        # deterministic driver subsequently sends this exact nonce through the host.
        await composer.fill(nonce)
        await expect(composer).to_have_value(nonce)
        after = await matched(image, await customer.screenshot())
        require(
            before["rgbaSha256"] != after["rgbaSha256"]
            and before["onScreen"]["pngSha256"] != after["onScreen"]["pngSha256"],
            "visible screenshot did not change after runner input",
        )

        loopback.fail_status = True
        await expect(frame.locator("#notice")).to_contain_text("Retry", timeout=10000)
        await expect(image).to_be_hidden()
        await matched(image, await customer.screenshot())
        require(
            loopback.injected == 1 and any(row[3] for row in bridge.calls),
            "missing real MCP error and recovery",
        )

        # Hold an actual pre-action ready snapshot across the driver's submit. The
        # attachment will receive a genuine terminal run_results while this response is delayed.
        bridge.delay = True
        await asyncio.wait_for(bridge.held.wait(), 10)
        require(bridge.calls[-1][:2] == ("ready", "live"), "delayed snapshot was not an actual live frame")
        if fail:
            # The real composer submits the nonce. Its transcript cannot satisfy the
            # tester’s visible handoff check when this disposable page hides it.
            await customer.locator("#messages").evaluate(
                "el => el.style.setProperty('display','none','important')"
            )
        expected_status = "failed" if fail else "passed"
        drive = await session.call_tool("drive_run", {"run_id": rid, "driver": "playwright"})
        require(not drive.is_error, "drive_run failed")
        async with asyncio.timeout(22):
            while True:
                final = await session.call_tool("run_results", {"run_id": rid})
                require(
                    not final.is_error and final.structured_content["runId"] == rid, "run_results mismatch"
                )
                if final.structured_content["status"] in {"passed", "failed", "interrupted"}:
                    require(
                        final.structured_content["status"] == expected_status, "unexpected driver verdict"
                    )
                    break
                await asyncio.sleep(0.2)
        await expect(customer.locator('#messages [data-role="user"]')).to_contain_text(nonce)
        await page.evaluate(
            "call => window.publishTool(call)", {"args": {"run_id": rid}, "result": wire(final)}
        )
        await expect(frame.locator("#status")).to_have_text(expected_status)
        require(
            not await image.is_visible(),
            "terminal notification still showed live pixels pending recorded evidence",
        )
        status = frame.locator("#status")
        await status.evaluate("""node => {
            window.reviewStatuses = [node.textContent];
            new MutationObserver(() => window.reviewStatuses.push(node.textContent))
                .observe(node, {childList:true, characterData:true, subtree:true});
        }""")
        bridge.release.set()
        await expect(frame.locator("#caption")).to_contain_text("Recorded", timeout=12000)
        await expect(frame.locator("#checks li").first).to_contain_text("Failed" if fail else "Passed")
        report = final.structured_content["failureReport"]
        if fail:
            require(
                report["runId"] == rid and report["screenshot"]["status"] == "at failure",
                "wrong failure evidence",
            )
            await expect(frame.locator("#report")).to_be_visible()
            await expect(frame.locator("#reason")).to_have_text(report["stopReason"])
            await expect(frame.locator("#observations li")).to_have_text(report["whatHappened"])
            await expect(frame.locator("#fixes li")).to_have_text(report["potentialFixes"])
            final_evidence = report["screenshot"]
        else:
            require(
                report is None and not await frame.locator("#report").is_visible(), "spurious failure report"
            )
            final_evidence = final.structured_content["evidence"][-1]
        name = final_evidence["url"].rsplit("/", 1)[1]
        terminal = await matched(image, (directory / rid / name).read_bytes())
        count = len(bridge.calls)
        await asyncio.sleep(2.6)
        require(count == len(bridge.calls), "terminal viewer continued polling")
        states = await status.evaluate("() => window.reviewStatuses")
        require(
            all(s == expected_status for s in states),
            f"delayed ready snapshot regressed terminal status: {states}",
        )

        # The dedicated opener should paint the recorded frame inside the iframe on
        # first delivery even when no more calls can be made through the host.
        opened = await session.call_tool("open_viewer", {"run_id": rid})
        require(not opened.is_error and opened.meta.get("viewerPng"), "missing private frame")
        await page.evaluate("call => window.mountViewer(call)", {"args":{"run_id":rid}, "result":wire(opened)})
        await matched(image, (directory / rid / name).read_bytes())
        await expect(frame.locator("#status")).to_have_text(expected_status)
        blank = await session.call_tool("open_viewer", {})
        await page.evaluate("call => window.mountViewer(call)", {"args":{}, "result":wire(blank)})
        await frame.locator("#chosen").fill(rid)
        await frame.get_by_role("button",name="Show browser").click()
        await expect(frame.locator("#status")).to_have_text(expected_status)
        await matched(image, (directory / rid / name).read_bytes())
        artifact_runs = [p.parent.name for p in directory.glob("*/observer.json")]
        require(artifact_runs == [rid], f"unexpected customer runs: {artifact_runs}")
        writes = [req for req in loopback.requests if req[0] != "GET"]
        require(
            writes == [("POST", "/runs"), ("POST", f"/runs/{rid}/drive")],
            f"unexpected service writes: {writes}",
        )
        require(
            set(outbound) == {shell_url + "/viewer-host", shell_url + "/resource"},
            "viewer issued a direct HTTP request outside the shell and resource",
        )
        require(not bridge.errors and bridge.max_pending == 1, f"invalid viewer requests: {bridge.errors}")
        require(
            any(row[:2] == (expected_status, "evidence") for row in bridge.calls),
            "missing terminal evidence read",
        )
        timeline = json.loads((directory / rid / "timeline.json").read_text())
        actions = [e["data"] for e in timeline if e["kind"] == "driver.action"]
        messages = [
            e for e in timeline if e["kind"] == "chat.message" and e["data"].get("source") == "composer"
        ]
        require(
            len(messages) == 1 and messages[0]["data"]["content"] == nonce, "missing unique nonce handoff"
        )
        require(
            actions == [{"driver": "playwright", "action": "send customer message"}],
            "unexpected driver actions",
        )
        return {
            "runId": rid,
            "resource": {"uri": uri, "mimeType": MIME, "sha256": digest(loopback.html)},
            "attachments": ["open_viewer"],
            "browser": viewer.version,
            "customerRuns": artifact_runs,
            "viewerTool": reader.name,
            "peakConcurrentReads": bridge.max_pending,
            "viewerInputReachedRunner": False,
            "serviceWritesBeforeCleanup": writes,
            "before": before,
            "afterRunnerTyped": after,
            "terminal": terminal,
            "driverActions": actions,
            "nonce": nonce,
            "hostMessageSeq": messages[0]["seq"],
            "probeVerdict": "passed",
            "runnerStatus": expected_status,
            "fault": "hide runner transcript before Send" if fail else None,
            "failureReason": report["stopReason"] if fail else None,
            "terminalStatusAfterDelayedReply": states,
            "readError": "one injected service HTTP 503; real MCP error; image hidden then recovered",
            "terminalEvidence": name,
            "terminalQuietMs": 2600,
        }
    finally:
        bridge.release.set()
        await viewer.close()
        await session.call_tool("close_run", {"run_id": rid})


async def isolated_case(tester, fail):
    tester = tester.resolve()
    with tempfile.TemporaryDirectory(prefix="pd-live-view-") as tmp:
        directory = Path(tmp)
        artifacts = directory / "runs"
        env = dict(os.environ, PD_HEADED="0", PD_CHROME_CHANNEL="chrome", PYTHONDONTWRITEBYTECODE="1")
        for key in ("OPENAI_API_KEY", "PD_COMPUTER_MODEL"):
            env.pop(key, None)
        async with AsyncExitStack() as stack:
            host_port, tester_port, mcp_port = (free_port() for _ in range(3))
            await launch(
                stack,
                directory,
                "host",
                host_port,
                ["-m", "host", "--handoff-only", "--port", str(host_port)],
                env,
            )
            await launch(
                stack,
                directory,
                "tester",
                tester_port,
                [
                    str(tester / "service.py"),
                    "--host-url",
                    f"http://127.0.0.1:{host_port}",
                    "--port",
                    str(tester_port),
                    "--timeout",
                    "12",
                    "--artifacts",
                    str(artifacts),
                ],
                env,
            )
            http = await stack.enter_async_context(Http())
            loopback = Loopback(f"http://127.0.0.1:{tester_port}", http)
            app = web.Application()
            app.router.add_route("*", "/{tail:.*}", loopback.handle)
            site = web.AppRunner(app)
            await site.setup()
            stack.push_async_callback(site.cleanup)
            server = web.TCPSite(site, "127.0.0.1", 0)
            await server.start()
            shell = f"http://127.0.0.1:{site.addresses[0][1]}"
            await launch(
                stack,
                directory,
                "mcp",
                mcp_port,
                [str(tester / "plugin-journey-tester" / "server.py"), "--http-port", str(mcp_port)],
                dict(env, PD_TESTER_URL=shell),
            )
            engine = await stack.enter_async_context(async_playwright())
            rx, tx = await stack.enter_async_context(
                streamable_http_client(f"http://127.0.0.1:{mcp_port}/mcp")
            )
            session = await stack.enter_async_context(
                ClientSession(rx, tx, extensions={"io.modelcontextprotocol/ui": {"mimeTypes": [MIME]}})
            )
            return await review(session, loopback, shell, artifacts, engine, fail)


def tested_revision(tester):
    implementation = subprocess.check_output(
        ["git", "-C", str(tester), "rev-parse", "HEAD"], text=True
    ).strip()
    changes = subprocess.check_output(
        ["git", "-C", str(tester), "status", "--porcelain", "--", "."], text=True
    )
    return {"testerCommit": implementation, "testerModified": bool(changes), "mcpSDK": version("mcp")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tester-dir", type=Path, default=ROOT / "tester")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--case", choices=["both", "healthy", "hidden-transcript"], default="both")
    args = parser.parse_args()
    revision = tested_revision(args.tester_dir)
    cases = ["healthy", "hidden-transcript"] if args.case == "both" else [args.case]
    results = {
        case: asyncio.run(isolated_case(args.tester_dir, case == "hidden-transcript")) for case in cases
    }
    require(revision == tested_revision(args.tester_dir), "tester working tree changed during verification")
    proof = json.dumps({**revision, "cases": results}, indent=2) + "\n"
    if args.receipt:
        args.receipt.write_text(proof)
    print(proof, end="")
