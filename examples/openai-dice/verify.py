"""Drive only newly created disposable runs. Use desktop Chrome and save real receipts."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin

from playwright.async_api import async_playwright, expect

from prepare import REVISION, UPSTREAM

HERE = Path(__file__).resolve().parent
OPENER = "call_server_tool"
ROLLER = "call_server_tool__roll_dice"


async def check(browser, variant, port, evidence):
    plan = json.loads((HERE / f"{variant}.plan.json").read_text())
    context = await browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
    try:
        http = context.request
        created = await http.post(f"http://127.0.0.1:{port}/runs", data={
            "scenario": variant, "request": plan["request"],
        })
        assert created.status == 201, (created.status, await created.text())
        run = await created.json()
        assert run["state"] == "ready", run
        url = run["url"]
        print(f"{variant} {url}", flush=True)
        page = await context.new_page()
        await page.goto(url)
        # Send the shared journey to this new run through its own HTTP message endpoint.
        submitted = await http.post(url + "/messages", data={"content": plan["request"]})
        assert submitted.status == 202
        iframe = page.locator('iframe[data-testid="widget"]')
        panel = page.frame_locator('iframe[data-testid="widget"]')
        roll = panel.get_by_role("button", name="Roll", exact=True)
        await expect(roll).to_be_visible(timeout=100_000)
        assert await iframe.get_attribute("sandbox") == "allow-scripts"
        result_check = plan["checks"][1]
        label = panel.locator(result_check["selector"])
        await expect(label).to_have_count(0)
        await roll.click()
        await expect(label).to_be_visible(timeout=30_000)
        observed = (await label.inner_text()).strip()
        events = await (await http.get(url + "/events")).json()

        def tool_pair(name, caller):
            calls = [e for e in events if e["kind"] == "tool.call" and
                     e["data"]["name"] == name and e["data"]["caller"] == caller]
            assert len(calls) == 1, (name, len(calls))
            call = calls[0]
            receipt, = [e for e in events if e["kind"] == "tool.result" and
                        e["data"]["callSeq"] == call["seq"] and not e["data"]["isError"]]
            return call, receipt

        open_call, open_receipt = tool_pair(OPENER, "assistant")
        call, receipt = tool_pair(ROLLER, "widget")
        assert call["data"]["arguments"] == {"sides": 6}
        die = json.loads(receipt["data"]["result"]["content"][0]["text"])
        assert die["sides"] == 6 and 1 <= die["rolled"] <= 6
        value = (await panel.locator("#call-server-tool-root .text-3xl").inner_text()).strip()
        assert value == str(die["rolled"])
        if variant == "openai-dice":
            assert observed == result_check["expectedText"], observed
        else:
            assert observed == "on a d20" and observed != result_check["expectedText"], observed

        await iframe.scroll_into_view_if_needed()
        await page.screenshot(path=str(evidence / f"{variant}-desktop.png"))
        await iframe.screenshot(path=str(evidence / f"{variant}-panel.png"))
        doc = await http.get(urljoin(url, await iframe.get_attribute("src")))
        assert doc.ok
        backend = next(e["data"] for e in events if e["kind"] == "assistant.backend.started")
        return {"scenario": variant, "runId": run["runId"], "url": url,
                "opener": {"name": OPENER, "caller": "assistant", "call": open_call["seq"], "result": open_receipt["seq"]},
                "roll": {"name": ROLLER, "caller": "widget", "call": call["seq"], "result": receipt["seq"], **die},
                "model": backend.get("model"), "backend": backend.get("backend"),
                "cliVersion": backend.get("cliVersion"),
                "resourceSha256": hashlib.sha256(await doc.body()).hexdigest(),
                "labelBefore": None, "labelExpected": result_check["expectedText"], "labelObserved": observed,
                "verdict": "pass" if observed == result_check["expectedText"] else "expected_failure_detected"}
    finally:
        await context.close()


async def verify(evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel="chrome")
        try:
            rows = await asyncio.gather(check(browser, "openai-dice", 9460, evidence),
                                        check(browser, "openai-dice-broken", 9461, evidence))
            report = {"source": UPSTREAM, "revision": REVISION, "chrome": browser.version,
                      "driver": "Playwright", "runs": rows}
            (evidence / "proof.json").write_text(json.dumps(report, indent=2) + "\n")
            print(json.dumps(report, indent=2))
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    asyncio.run(verify(parser.parse_args().evidence))
