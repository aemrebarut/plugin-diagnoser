"""Regression checks for static routes and post-click evidence from a rendered widget."""

import asyncio
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from plan import check_plan, drive_plan, load_plan
from playwright.async_api import async_playwright
from service import failure_report, scenario_routes


class RouteTests(unittest.TestCase):
    def test_builtin_and_legacy_routes_share_the_default_host(self):
        sample = Path(__file__).parent / "examples/followup.json"
        with TemporaryDirectory() as tmp:
            new = Path(tmp) / "second.json"
            new.write_text(json.dumps({**load_plan(sample), "scenario": "second"}))
            routes = scenario_routes(
                "http://localhost:8876/", sample, [("http://127.0.0.1:9460", new)]
            )
            for builtin in ("tasting-loops", "handoff"):
                self.assertEqual(routes[builtin], ("http://localhost:8876", None))
            self.assertEqual(
                routes["followup"], ("http://localhost:8876", load_plan(sample))
            )
            self.assertEqual(
                routes["second"], ("http://127.0.0.1:9460", load_plan(new))
            )
            with self.assertRaisesRegex(ValueError, "Duplicate route"):
                scenario_routes(
                    "http://localhost:8876", sample, [("http://localhost:80", sample)]
                )
            for bad in (
                "https://example.org",
                "http://example.org",
                "http://localhost:80/runs",
                "http://user@localhost",
                "http://localhost:70000",
            ):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    scenario_routes("http://localhost", None, [(bad, new)])


class ClickTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = await async_playwright().start()
        self.addAsyncCleanup(engine.stop)
        browser = await engine.chromium.launch(
            channel=os.getenv("PD_CHROME_CHANNEL", "chrome")
        )
        self.addAsyncCleanup(browser.close)
        page = await browser.new_page()
        await page.set_content(
            '<iframe data-testid="widget" sandbox="allow-scripts"></iframe>'
        )
        frame = page.frames[1]
        await frame.set_content('<button>Roll</button><span id="result"></span>')
        self.button = frame.get_by_role("button")
        self.text = frame.locator("#result")
        self.check = {
            "label": "Result visible",
            "afterClick": "button",
            "selector": "#result",
            "expectedText": "on a d6",
            "suggestion": "Render the returned sides.",
        }
        self.run = {"page": page, "plan": {"checks": [self.check]}, "passed": {}}
        self.events = [{"seq": 1, "kind": "tool.result", "data": {"isError": False}}]

    async def test_driver_click_and_independent_changed_text(self):
        await self.button.evaluate("""b => b.onclick = () => {
            document.querySelector('#result').textContent = 'on a d6'
        }""")
        notes = []
        driver = asyncio.create_task(
            drive_plan(self.run, lambda kind, data: notes.append(data))
        )
        self.assertEqual(await check_plan(self.run, self.events), {})
        await asyncio.wait_for(driver, timeout=5)
        proof = (await check_plan(self.run, self.events))["Result visible"]
        self.assertEqual(proof["visibleText"], "on a d6")
        self.assertEqual(notes[0]["selector"], "button")

    async def test_tool_receipt_and_preexisting_label_cannot_pass(self):
        self.assertEqual(await check_plan(self.run, self.events), {})
        await self.button.evaluate("""b => {
            b.onclick = () => { document.querySelector('#result').textContent = 'on a d6' };
            b.click();
        }""")
        self.assertEqual(await check_plan(self.run, self.events), {})  # Scripted click.
        await self.button.click()
        self.assertEqual(
            await check_plan(self.run, self.events), {}
        )  # No visible transition.
        self.assertEqual(self.run["comparison"]["before"], "on a d6")

    async def test_legacy_click_and_result_field_still_use_the_same_receipt(self):
        open_check = {"label": "Opened", "tool": "open", "caller": "assistant"}
        visible_check = {
            **open_check,
            "label": "Board visible",
            "selector": "#result",
            "resultField": "board",
        }
        self.run["plan"] = {
            "checks": [open_check, visible_check],
            "clicks": [{"after": "Opened", "selector": "button"}],
        }
        event = {
            "seq": 2,
            "kind": "tool.result",
            "data": {
                "callSeq": 1,
                "name": "open",
                "caller": "assistant",
                "result": {"structuredContent": {"board": "Round one"}},
            },
        }
        await self.button.evaluate("""b => b.onclick = () => {
            document.querySelector('#result').textContent = 'Round one'
        }""")
        self.run["passed"].update(await check_plan(self.run, [event]))
        self.assertEqual(list(self.run["passed"]), ["Opened"])
        self.assertEqual(await check_plan(self.run, [event]), {})
        await asyncio.wait_for(drive_plan(self.run, lambda *args: None), timeout=5)
        proof = (await check_plan(self.run, [event]))["Board visible"]
        self.assertEqual((proof["seq"], proof["visibleText"]), (2, "Round one"))

    async def test_revised_labels_require_a_new_turn_delivery_and_rendered_order(self):
        plan = load_plan(
            Path(__file__).resolve().parents[1] / "examples/drawio/drawio.plan.json"
        )
        first, revision = plan["checks"]
        self.run.update(plan=plan, request="Investigate our diagram update")
        frame = self.run["page"].frames[1]
        await frame.set_content('<div id="diagram-container"></div><div>Approve</div>')
        container = frame.locator("#diagram-container")

        async def render(labels):
            await container.evaluate(
                "(el, labels) => el.replaceChildren(...labels.map(label => "
                "{const s = document.createElement('span'); s.textContent=label; return s}))",
                labels,
            )

        events = []

        def turn(message, labels):
            start = len(events) + 1
            records = [
                (
                    "chat.message",
                    {"role": "user", "source": "composer", "content": message},
                ),
                ("assistant.started", {"userMessageSeq": start}),
                ("tool.call", {"caller": "assistant", "name": "create_diagram"}),
                (
                    "tool.result",
                    {
                        "caller": "assistant",
                        "name": "create_diagram",
                        "callSeq": start + 2,
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": json.dumps({"xml": " ".join(labels)}),
                                }
                            ]
                        },
                    },
                ),
                ("widget.published", {"callSeq": start + 2}),
                (
                    "widget.notified",
                    {
                        "revision": start + 4,
                        "methods": ["ui/notifications/tool-result"],
                    },
                ),
            ]
            events.extend(
                {"seq": start + i, "kind": k, "data": d}
                for i, (k, d) in enumerate(records)
            )

        before, after = first["expectedLabels"], revision["expectedLabels"]
        turn(plan["request"], before)
        await render(before)
        self.run["passed"].update(await check_plan(self.run, events))
        self.assertIn(first["label"], self.run["passed"])
        await render(after)
        self.assertEqual(
            await check_plan(self.run, events), {}
        )  # Reusing first result is insufficient.
        turn(revision["followUp"], after)
        self.assertEqual(
            await check_plan(self.run, events[:-1]), {}
        )  # New revision not delivered.
        await render(before)
        self.assertEqual(
            await check_plan(self.run, events), {}
        )  # Approve is outside the diagram.
        self.assertEqual(self.run["comparison"]["observed"], before)
        await render(["Request", "Approve", "Review", "Refund"])
        self.assertEqual(await check_plan(self.run, events), {})
        await render(after)
        proof = (await check_plan(self.run, events))[revision["label"]]
        self.assertEqual(
            (proof["userMessageSeq"], proof["seq"], proof["notificationSeq"]),
            (7, 10, 12),
        )

    async def test_hidden_result_and_wrong_label_return_failure_evidence(self):
        self.assertEqual(await check_plan(self.run, self.events), {})
        await self.button.click()
        await self.text.evaluate(
            "node => {node.hidden = true; node.textContent = 'on a d6'}"
        )
        self.assertEqual(await check_plan(self.run, self.events), {})
        self.assertIsNone(self.run["comparison"]["observed"])
        await self.text.evaluate(
            "node => {node.hidden = false; node.textContent = 'on a d20'}"
        )
        self.assertEqual(await check_plan(self.run, self.events), {})
        report = failure_report(
            {
                "runId": "example",
                "status": "failed",
                "firstFailed": self.check["label"],
                "comparison": self.run["comparison"],
                "watchUrl": "http://localhost/watch/example",
                "evidence": [
                    {
                        "label": "failed",
                        "url": "http://localhost/watch/example/evidence/step-01.png",
                    }
                ],
            },
            [],
        )
        self.assertIn("observed 'on a d20'", report["whatHappened"][-1])
        self.assertEqual(report["potentialFixes"], ["Render the returned sides."])
        self.assertEqual(report["screenshot"]["status"], "at failure")
