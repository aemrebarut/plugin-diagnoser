# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["aiohttp==3.14.5", "mcp==1.30.0", "playwright==1.65.3"]
# ///
"""Run a synthetic multi-origin MCP widget journey against the host in --checkout."""
import argparse
import asyncio
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import httpx
from playwright.async_api import Error as BrowserError, async_playwright, expect

from fixture import Fixture, URI, listener


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def revision(checkout):
    def git(*args):
        return subprocess.check_output(["git", "-C", checkout, *args], text=True).strip()
    return {"commit": git("rev-parse", "HEAD"), "changesToHost": git(
        "status", "--porcelain", "--", "host", "onboarding", "conversation", "tester/browser.py")}


@asynccontextmanager
async def host(checkout, fx, http):
    with tempfile.TemporaryDirectory(prefix="pd-compat-host-") as tmp:
        path = Path(tmp, "scenario.json")
        path.write_text(json.dumps({"name": "compat", "connection": {"url": fx.mcp, "bearerEnv": "PD_COMPAT_TOKEN"},
                                    "open": {"name": "open_a", "arguments": {}}}))
        with listener() as sock:
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "PD_COMPAT_TOKEN": fx.bearer, "PYTHONDONTWRITEBYTECODE": "1"}
        with Path(tmp, "host.log").open("w+") as log:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "host", "--port", str(port), "--scenario", str(path),
                cwd=checkout, env=env, stdout=log, stderr=log)
            run = None
            try:
                for _ in range(200):
                    if proc.returncode is not None:
                        log.seek(0)
                        raise RuntimeError("Host startup failed: " + log.read()[-700:].replace(fx.bearer, "[redacted]"))
                    try:
                        if (await http.get(base + "/static/host.js")).is_success:
                            break
                    except httpx.ConnectError:
                        pass
                    await asyncio.sleep(0.1)
                else:
                    raise RuntimeError("Host startup timed out")
                response = await http.post(base + "/runs", json={"scenario": "compat", "request": "Test the fixture panes"})
                response.raise_for_status()
                run = response.json()["url"]
                require(response.json()["state"] == "ready", "host target discovery failed")
                yield run
            finally:
                try:
                    if run:
                        await http.delete(run)
                finally:
                    if proc.returncode is None:
                        proc.terminate()
                    await proc.wait()


class Network:
    """Observe browser traffic without intercepting, routing or modifying a request."""
    def __init__(self, context, fixture):
        self.fixture = fixture
        self.requests = []
        self.documents = []
        self.leaks = set()
        self.pending = []
        self.responses = 0
        self.observed = set()
        context.on("request", self.started)
        context.on("requestfinished", self.finished)

    def started(self, req):
        self.observed.add(req)
        self.pending.append(asyncio.create_task(self.request(req)))

    def finished(self, req):
        if req in self.observed:
            self.pending.append(asyncio.create_task(self.response(req)))

    def inspect(self, data, channel):
        if self.fixture.bearer.encode() in data:
            self.leaks.add(channel)

    async def request(self, req):
        headers = await req.all_headers()
        self.inspect(json.dumps([req.url, headers]).encode(), "request URL or headers")
        self.inspect(req.post_data_buffer or b"", "request body")
        if "authorization" in headers:
            self.leaks.add("browser Authorization header")
        self.requests.append(req.url)

    async def response(self, req):
        response = await req.response()
        self.inspect(json.dumps(await response.all_headers()).encode(), "response headers")
        self.inspect(await response.body(), "response body")
        self.responses += 1
        if req.resource_type == "document" and req.frame.parent_frame:
            self.documents.append({"url": req.url, "csp": await response.header_value("content-security-policy")})

    async def finish(self):
        while self.pending:
            pending, self.pending = self.pending, []
            await asyncio.gather(*pending)


async def open_widget(page, http, run, label):
    prompt = f"Please call open_{label} once to display widget {label}. Then wait."
    await page.get_by_test_id("composer").fill(prompt)
    await page.get_by_test_id("send").click()
    panel = page.frame_locator('[data-testid="widget"]')
    deadline = asyncio.get_running_loop().time() + 180
    while asyncio.get_running_loop().time() < deadline:
        # The host replaces the iframe when the model opens the next URI.
        try:
            await expect(panel.locator("#result")).to_have_text(label, timeout=1500)
        except AssertionError:
            pass
        else:
            return panel
        events = (await http.get(run + "/events")).json()
        errors = [e["data"].get("message") for e in events if e["kind"] in {"assistant.error", "widget.error", "target.error"}]
        if errors:
            raise RuntimeError(f"Opening widget {label}: {errors[-1]}")
        await asyncio.sleep(0.2)
    raise AssertionError(f"No initialized widget displayed the open_{label} result")


async def snapshot(panel):
    await expect(panel.locator("body")).to_have_attribute("data-settled", "yes")
    await panel.locator("body").evaluate("""() => document.readyState === "complete" ||
      new Promise(resolve => addEventListener("load", resolve, {once: true}))""")
    return await panel.locator("body").evaluate("""() => ({
      result: id("result").textContent, bundle: id("bundle").textContent,
      api: id("api").textContent, cors: id("cors").textContent, outside: id("outside").textContent,
      preflight: id("preflight").textContent,
      image: [id("photo").naturalWidth, id("photo").naturalHeight],
      color: getComputedStyle(id("swatch")).color, violations: blocked
    })""")


def check_network(proof, fixture, network, console):
    a, b = proof["widgets"]["a"], proof["widgets"]["b"]
    gets = [h for h in fixture.hits if h["method"] == "GET"]
    direct = Counter((h["origin"], h["path"]) for h in gets)
    expected = {("assets", "/a/panel.css"), ("assets", "/a/panel.js"), ("assets", "/a/square.svg"),
                ("api", "/a/data"), ("nocors", "/a/data")}
    require(a["bundle"] == "bundle executed", "declared external JavaScript did not execute")
    require(a["image"] == [7, 5] and a["color"] == "rgb(19, 73, 121)", "declared image/style did not render")
    require(a["api"] == fixture.value, "declared API response did not appear in the DOM")
    preflight = [h for h in fixture.hits if h["path"] == "/a/preflight"]
    require(len(preflight) == 1 and preflight[0]["method"] == "OPTIONS" and preflight[0]["status"] == 403
            and preflight[0]["originHeader"] == "null" and preflight[0]["requestedMethod"] == "GET"
            and (preflight[0]["requestedHeaders"] or "").lower() == "x-fixture-probe" and a["preflight"] == "unreadable",
            "declared custom-header fetch did not stop at the origin's rejected preflight")
    require(len(fixture.hits) == len(expected) + 1, "unexpected origin request outside expected GETs and OPTIONS")
    require(set(direct) == expected and all(n == 1 for n in direct.values()), "unexpected origin server receipts")
    for role, path in expected:
        require(network.requests.count(fixture.origins[role] + path) == 1, f"missing direct browser request to {role}{path}")
    require(all(h["status"] == 200 for h in gets) and
            all(h["fetchMode"] and not h["authorization"] for h in fixture.hits),
            "asset or API request did not arrive as an ordinary credential-free browser fetch")
    api = {h["origin"]: h for h in fixture.hits if h["path"] == "/a/data"}
    require(api["api"]["originHeader"] == api["nocors"]["originHeader"] == "null", "expected opaque iframe Origin")
    require(a["cors"] == "unreadable" and api["api"]["cors"] == "*" and api["nocors"]["cors"] is None
            and any(fixture.origins["nocors"] in line and "CORS" in line for line in console),
            "missing-CORS response not differentiated from readable success")
    def blocked(view, role, directive):
        origin = fixture.origins[role]
        return any(v["directive"].startswith(directive) and
                   (v["uri"] == origin or v["uri"].startswith(origin + "/")) for v in view["violations"])
    require(a["outside"] == "unreadable" and blocked(a, "outside", "connect-src"), "undeclared API missing CSP evidence")
    require(b["bundle"] == "pending" and b["image"] == [0, 0] and b["color"] != a["color"]
            and b["api"] == "unreadable" and blocked(b, "api", "connect-src")
            and all(blocked(b, "assets", kind) for kind in ["script-src", "style-src", "img-src"]),
            "widget B inherited a declared asset/API origin from widget A")
    require(fixture.mcp_calls["POST"] and not network.leaks and
            not any(url.startswith(fixture.mcp) for url in network.requests), "browser credential or target exposure")


@asynccontextmanager
async def customer_page(args, run):
    if args.direct:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel=args.channel)
            try:
                context = await browser.new_context(viewport={"width": 1100, "height": 800})
                yield await context.new_page()
            finally:
                await browser.close()
    else:
        # Load the tester from the same checkout as the host process under review.
        sys.path.insert(0, str(args.checkout))
        from tester.browser import Browser
        os.environ["PD_CHROME_CHANNEL"] = args.channel
        tester = Browser()
        await tester.start()
        try:
            page, _ = await tester.attach(run.rsplit("/", 1)[-1], run)
            yield page
        finally:
            await tester.stop()


async def exercise(args, proof, output):
    fx = Fixture()
    async with fx.serve(), httpx.AsyncClient(trust_env=False, timeout=30) as http, host(args.checkout, fx, http) as run:
        async with customer_page(args, run) as page:
            console = []
            page.on("console", lambda msg: console.append(msg.text) if "CORS" in msg.text else None)
            network = Network(page.context, fx)
            proof.update(browser=await page.evaluate("navigator.userAgent"),
                         driver="direct" if args.direct else "tester.Browser.attach",
                         run=run.rsplit("/", 1)[-1], origins=fx.origins,
                         apiValue=fx.value, widgets={})
            try:
                # Browser.attach opens the shell before it returns. Reload the same run
                # with the network observer installed to inspect shell and panel traffic.
                await page.goto(run)
                for label in ["a", "b", "c"]:
                    panel = await open_widget(page, http, run, label)
                    sandbox = await page.get_by_test_id("widget").get_attribute("sandbox")
                    require(sandbox is not None and set(sandbox.split()) == {"allow-scripts"}, "iframe sandbox changed")
                    if label == "c":
                        button = panel.get_by_role("button", name="Select fruit")
                        await button.click()
                        await expect(panel.get_by_role("button", name="selected")).to_be_visible()
                        proof["widgets"][label] = {"result": await panel.locator("#result").inner_text(), "button": "selected"}
                    else:
                        proof["widgets"][label] = await snapshot(panel)
                    await page.get_by_test_id("widget").screenshot(path=output / f"{label}.png")
                await network.finish()
                proof.update(originReceipts=list(fx.hits), corsConsole=list(console), iframeDocuments=list(network.documents),
                             credentialChecks={"exposures": sorted(network.leaks), "requestsInspected": len(network.requests),
                                               "finishedResponsesInspected": network.responses,
                                               "authenticatedMcpMethods": dict(fx.mcp_calls)},
                             browserFixtureRequests=[url for url in network.requests if urlsplit(url).netloc in {
                                 urlsplit(origin).netloc for origin in fx.origins.values()}],
                             targetOpens=list(fx.opens))
                events = (await http.get(run + "/events")).json()
                proof["hostEvents"] = [{k: row[k] for k in ["seq", "kind"]} |
                                       {k: row["data"][k] for k in ["uri", "name", "caller", "backend", "cliVersion"]
                                        if k in row["data"]} for row in events if row["kind"] in
                                       {"assistant.backend.started", "tool.call", "widget.published", "widget.ready"}]
                require(fx.opens == ["a", "b", "c"], "expected one MCP opener per panel in the same run")
                require(len(network.documents) == 3, "expected three delivered iframe documents")
                require(any(e["kind"] == "assistant.backend.started" for e in proof["hostEvents"]),
                        "host recorded no responding backend")
                for label in ["a", "b", "c"]:
                    require(any(e["kind"] == "tool.call" and e.get("caller") == "assistant"
                                and e.get("name") == "open_" + label for e in proof["hostEvents"]),
                            f"missing model-issued opener for widget {label}")
                    require(any(e["kind"] == "widget.ready" and e.get("uri") == URI.format(label)
                                for e in proof["hostEvents"]), f"no host handshake for widget {label}")
                check_network(proof, fx, network, console)
                if not args.direct:
                    # Try the assigned page itself while the destination is declared by its live widget.
                    panel = await open_widget(page, http, run, "a")
                    require((await snapshot(panel))["bundle"] == "bundle executed", "reopened A did not load")
                    landing = fx.origins["assets"] + "/a/landing"
                    try:
                        await page.goto(landing, timeout=10000)
                    except BrowserError as exc:
                        require("net::ERR_" in str(exc), "navigation did not return a browser network error")
                        failure = str(exc).splitlines()[0]
                    else:
                        raise AssertionError("assigned top-level page navigated to the external asset origin")
                    require(not any(h["path"] == "/a/landing" for h in fx.hits), "external navigation reached the server")
                    proof["navigation"] = {"activeWidget": "a", "url": landing, "chromium": failure, "serverHits": 0}
            finally:
                await network.finish()
                require(not network.leaks, "browser credential exposure")


def main():
    logging.getLogger().setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, default=Path.cwd())
    parser.add_argument("--channel", default="chrome", help="Chromium channel (default: installed Google Chrome)")
    parser.add_argument("--direct", action="store_true", help="Isolate host policy using a plain Chromium context")
    parser.add_argument("--out", type=Path, help="New evidence directory; default: private temporary directory")
    args = parser.parse_args()
    args.checkout = args.checkout.resolve()
    output = args.out or Path(tempfile.mkdtemp(prefix="pd-compat-"))
    if args.out:
        output.mkdir(parents=True, exist_ok=False)
    print(f"Evidence: {output}", flush=True)
    proof = {"utc": datetime.now(timezone.utc).isoformat(), **revision(args.checkout)}
    try:
        asyncio.run(exercise(args, proof, output))
        proof["result"] = "pass"
    except Exception as exc:
        proof.update(result="fail", error=str(exc))
    (output / "proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(proof.get("error", "All widget compatibility checks passed."))
    return int(proof["result"] != "pass")


if __name__ == "__main__":
    sys.exit(main())
