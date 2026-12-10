"""Exercise a real handoff-only host, including two deliberately broken runs."""

import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright


def json_request(url, body=None):
    req = Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=60) as response:
        return json.load(response)


def verify(engine, viewer, service, artifacts, fault):
    run = json_request(
        service + "/runs", {"scenario": "handoff", "request": "Verify customer input"}
    )
    run_id = run["runId"]
    directory = artifacts / run_id
    observer = json.loads((directory / "observer.json").read_text())
    browser = engine.chromium.connect_over_cdp(observer["cdp"])
    (page,) = [
        p for ctx in browser.contexts for p in ctx.pages if p.url == observer["url"]
    ]
    if fault == "hide-customer-message":
        # Inject a visible rendering fault into this disposable page. The actual
        # host still receives the input and records the composer event.
        page.locator("#messages").evaluate("el => el.hidden = true")
    elif fault == "close-customer-page":
        page.close()

    json_request(f"{service}/runs/{run_id}/drive", {"driver": "playwright"})
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = json_request(f"{service}/runs/{run_id}")
        if result["status"] != "running":
            break
        time.sleep(0.15)
    expected_status = "passed" if fault == "none" else "failed"
    assert result["status"] == expected_status, result
    report = result["failureReport"]
    assert (
        report == json.loads((directory / "result.json").read_text())["failureReport"]
    )
    if fault != "none":
        assert (
            result["firstFailed"]
            and report["whatHappened"]
            and report["potentialFixes"]
        )
        shot = report["screenshot"]
        assert shot["status"] == (
            "at failure"
            if fault == "hide-customer-message"
            else "last available before failure"
        )
        assert shot["url"].startswith(run["watchUrl"] + "/evidence/")
        with urlopen(shot["url"]) as image:
            assert image.read(8) == b"\x89PNG\r\n\x1a\n"
        viewer.goto(run["watchUrl"])
        expect(viewer.get_by_role("heading", name="What happened")).to_be_visible()
        expect(viewer.locator("#fixes li").first).to_be_visible()
        expect(viewer.locator("#failure-image")).to_have_attribute("src", shot["url"])
        expect(viewer.locator("#capture")).to_contain_text(shot["status"])
    return {
        "runId": run_id,
        "case": fault,
        "status": expected_status,
        "watchUrl": run["watchUrl"],
        "screenshot": report and report["screenshot"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "service", help="Tester configured with a handoff-only host and --timeout 8"
    )
    parser.add_argument("--artifacts", type=Path, default=Path("runs/tester"))
    args = parser.parse_args()
    with sync_playwright() as engine:
        viewer_browser = engine.chromium.launch(channel="chrome")
        viewer = viewer_browser.new_page()
        for case in ("none", "hide-customer-message", "close-customer-page"):
            print(
                json.dumps(verify(engine, viewer, args.service, args.artifacts, case)),
                flush=True,
            )
        viewer_browser.close()
