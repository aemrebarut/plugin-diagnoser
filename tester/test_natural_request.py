"""Natural-language journey discovery, browser selection, and staged customer input."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from aiohttp import web
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from driver import playwright_drive
from plan import load_plan
from service import create, drive, register_journey


class NaturalRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_preserves_request_without_creating_a_run(self):
        dice = load_plan(
            Path(__file__).parents[1] / "examples/openai-dice/openai-dice.plan.json"
        )
        routes = {"openai-dice": ("http://127.0.0.1:1", dice)}
        original = "In my XYZ plugin, test whether clicking ABC and doing DEF works."
        for selection in ({}, {"scenario": "XYZ"}):
            with self.subTest(selection=selection):
                # No HTTP client or browser is supplied. Discovery must only read the configured routes.
                request = SimpleNamespace(
                    app={"routes": routes},
                    json=AsyncMock(return_value={"request": original, **selection}),
                )
                result = json.loads((await create(request)).text)
                self.assertEqual(result["status"], "needs_journey")
                self.assertEqual(result["request"], original)
                self.assertNotIn("runId", result)
                self.assertNotIn("nextAction", result)
                handoff = result["ifNoMatch"]
                self.assertIn(original, handoff["workspaceAgentTask"])
                self.assertTrue(handoff["guide"].endswith("docs/agent-setup.md#bring-your-own-plugin"))
                (option,) = result["availableJourneys"]
                self.assertEqual(option["scenario"], "openai-dice")
                self.assertIn("Roll shows a six-sided die", option["checks"])
                self.assertNotIn("selector", json.dumps(option))
                self.assertNotIn("127.0.0.1", json.dumps(option))

    async def test_host_rejected_name_returns_other_options_without_retry(self):
        response = SimpleNamespace(
            status=400,
            content_type="application/json",
            json=AsyncMock(
                return_value={"error": "Unknown scenario", "available": "handoff"}
            ),
        )
        http = Mock()
        http.post.return_value = AsyncMock()
        http.post.return_value.__aenter__.return_value = response
        routes = {
            "handoff": ("http://localhost:8876", None),
            "tasting-loops": ("http://localhost:8876", None),
        }
        req = SimpleNamespace(
            app={"routes": routes, "http": http},
            json=AsyncMock(
                return_value={
                    "scenario": "tasting-loops",
                    "request": "Rank three names",
                }
            ),
        )
        result = json.loads((await create(req)).text)
        self.assertEqual(result["status"], "needs_journey")
        self.assertEqual(
            [j["scenario"] for j in result["availableJourneys"]], ["handoff"]
        )
        http.post.assert_called_once()
        self.assertNotIn("runId", result)

    async def test_custom_plan_persists_and_opens_on_the_original_target(self):
        plan = load_plan(Path(__file__).parents[1] / "examples/drawio/drawio-broken.plan.json")
        routes = {"drawio-broken": ("http://localhost:9412", plan)}
        with TemporaryDirectory() as tmp:
            app = {"routes": routes, "artifacts": Path(tmp)}
            def request(body):
                return SimpleNamespace(app=app, json=AsyncMock(return_value=body))
            template = await register_journey(request({"target": "drawio-broken"}))
            custom = json.loads(template.text)["template"]
            custom["checks"][1]["expectedLabels"] = ["A", "B", "B2", "C"]
            registration = {"target": "drawio-broken", "plan": custom}
            receipt = json.loads((await register_journey(request(registration))).text)
            self.assertEqual(receipt, json.loads((await register_journey(request(registration))).text))
            self.assertEqual(plan["checks"][1]["expectedLabels"][2], "Approve")
            # A fresh tester process can resolve the handle from its artifacts directory.
            app = {"routes": routes, "artifacts": Path(tmp), "http": Mock()}
            app["http"].post.return_value = AsyncMock()
            app["http"].post.return_value.__aenter__.return_value.status = 503
            with self.assertRaises(web.HTTPBadGateway):
                await create(request({"scenario": receipt["scenario"], "request": "Insert B2"}))
            app["http"].post.assert_called_once_with("http://localhost:9412/runs",
                json={"scenario": "drawio-broken", "request": "Insert B2"}, allow_redirects=False)
            invalid = {**custom, "checks": [{"label":"label", "tool":"open", "caller":"assistant", "expectedText":"silently ignored"}]}
            for body in ({"target":"http://example.org", "plan":custom},
                         {"target":"drawio-broken", "plan":invalid}):
                with self.assertRaises(web.HTTPBadRequest):
                    await register_journey(request(body))

    async def test_staged_input_preserves_the_issue_as_the_run_title(self):
        title = "In my diagram plugin, test that adding Approve on the second turn updates the diagram."
        opening = "Draw a diagram containing only Start."
        for plan, expected, source in [
            ({"request": opening, "checks": []}, opening, "plan.request"),
            ({"checks": []}, title, "request"),
            ({"request": " ", "checks": []}, title, "request"),
            (None, title, "request"),
        ]:
            page = Mock()
            composer, send = AsyncMock(), AsyncMock()
            page.get_by_test_id.side_effect = {
                "composer": composer,
                "send": send,
            }.__getitem__
            run = {
                "request": title,
                "instructions": title,
                "nonce": None,
                "scenario": "diagram",
                "plan": plan,
                "page": page,
            }
            note = Mock()
            await playwright_drive(run, note, AsyncMock())
            composer.fill.assert_awaited_once_with(expected)
            send.click.assert_awaited_once()
            self.assertEqual(run["request"], title)
            self.assertEqual(run["instructions"], title)
            note.assert_any_call(
                "driver.input",
                {"driver": "playwright", "source": source, "content": expected},
            )

    async def test_local_default_and_blocked_computer_use_retry(self):
        run = {"status": "ready", "requestedDriver": None}
        request = SimpleNamespace(app={}, json=AsyncMock(return_value={}))
        with (
            patch("service.get_run", return_value=run),
            patch("service.note"),
            patch("service.write_result"),
            patch("service.result", side_effect=lambda r: {"status": r["status"]}),
            patch("service.execute", new_callable=AsyncMock) as execute,
            patch.dict(os.environ, {"OPENAI_API_KEY": "", "PD_COMPUTER_MODEL": ""}),
        ):
            await drive(request)
            await run.pop("task")
            execute.assert_awaited_once_with(request.app, run, "playwright")
            run["status"] = "ready"
            request.json.return_value = {"driver": "gpt-computer-use"}
            await drive(request)
            self.assertEqual(run["status"], "blocked")
            request.json.return_value = {}
            await drive(request)
            self.assertEqual(run["requestedDriver"], "gpt-computer-use")
            self.assertEqual(run["status"], "blocked")
            execute.assert_awaited_once()
