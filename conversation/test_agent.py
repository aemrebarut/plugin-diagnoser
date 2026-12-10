"""Regression checks for what a model is allowed to see and submit."""

from copy import deepcopy
import json
import unittest
from unittest.mock import AsyncMock, patch

from .agent import run_turn
from .codex_backend import RateLimited
from .tasting_work import Work


def batch():
    return {"structuredContent": {
        "plan": {"batchId": "b", "brief": "Test", "writerInstruction": "Write",
                 "writers": [{"candidateId": "c", "instructions": ["Short"]}],
                 "judgeInstruction": "Measure", "judges": [{"rubricId": "r", "rubric": "Short?", "order": ["c"]}]},
        "submit": {"tool": "taste.submitBatch", "arguments": {"sessionId": "s", "expectedRevision": 1,
                   "result": {"batchId": "b", "names": {"c": None}, "scores": {"r": {"c": None}}}}},
    }}


class WorkTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_delegated_values_for_exact_claim(self):
        assignment = AsyncMock(side_effect=['{"name":"Pear"}', '{"c":4}'])
        work = Work(assignment, AsyncMock())
        work.claim("taste.batch", {"sessionId": "s", "batchId": "b"}, batch())
        self.assertFalse(work.permits("taste.submitBatch", {}))
        response = await work.delegate("one")
        submit = json.loads(response["content"][0]["text"])
        self.assertTrue(work.permits(submit["tool"], submit["arguments"]))
        judge = json.loads(assignment.await_args_list[1].args[0])
        self.assertEqual(judge, dict(assignment="Measure", brief="Test", rubric="Short?",
                                     candidates=[dict(id="c", name="Pear")]))
        wrong = deepcopy(submit["arguments"])
        wrong["result"]["scores"]["r"]["c"] = 5
        self.assertFalse(work.permits(submit["tool"], wrong))
        work.claim("taste.batch", {"sessionId": "other", "batchId": "b"}, batch())
        self.assertFalse(work.permits(submit["tool"], submit["arguments"]))

    @patch("conversation.tasting_work.asyncio.sleep", new_callable=AsyncMock)
    async def test_failed_worker_cannot_be_replaced_by_parent(self, sleep):
        target = AsyncMock(return_value=batch())
        assignment = AsyncMock(side_effect=RateLimited("Model provider rate-limited this request (HTTP 429)."))
        emit = AsyncMock()

        async def model(history, tools, dispatch, instructions, observe):
            await dispatch("taste.batch", {"sessionId": "s", "batchId": "b"})
            self.assertTrue((await dispatch("delegate_assignments", {}))["isError"])
            self.assertTrue((await dispatch("taste.submitBatch", {"sessionId": "s", "result": {}}))["isError"])
            return "Delegation failed. Nothing submitted."

        await run_turn([], [{"name": n, "inputSchema": {}} for n in ("taste.batch", "taste.submitBatch")],
                       target, emit, complete=model, assignment=assignment)
        self.assertEqual(sleep.await_count, 2)
        target.assert_awaited_once_with("taste.batch", {"sessionId": "s", "batchId": "b"})
        events = [c.args for c in emit.await_args_list]
        self.assertTrue(any(k == "assistant.tool.blocked" for k, _ in events))
        failure = next(d for k, d in events if k == "assistant.delegation.completed")
        self.assertEqual((failure["ok"], failure["failed"], failure["role"]), (False, 1, "writer"))
        self.assertIn("429", failure["reasons"][0])


class VisibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_panel_turn_receives_history_and_only_model_visible_tools_and_results(self):
        history = [{"role": "user", "content": "Open my panel."},
                   {"role": "assistant", "content": "Ready."},
                   {"role": "user", "content": "Submitted preferences. groupId=g sessionId=s"}]
        content = [{"type": "text", "text": "accepted"}]
        target = AsyncMock(return_value={"content": content, "_meta": {"widgetOnly": "secret"}})
        tools = [{"name": "visible", "inputSchema": {"type": "object"}},
                 {"name": "appOnly", "_meta": {"ui": {"visibility": ["app"]}}}]

        async def model(messages, listed, dispatch, instructions, observe):
            self.assertEqual(messages, history)
            self.assertEqual([t["name"] for t in listed], ["visible"])
            self.assertTrue((await dispatch("appOnly", {}))["isError"])
            self.assertTrue((await dispatch("unrelated", {}))["isError"])
            self.assertEqual(await dispatch("visible", {}), {"content": content})
            return "Done."

        self.assertEqual(await run_turn(history, tools, target, AsyncMock(), complete=model,
                                        assignment=AsyncMock()), "Done.")
        target.assert_awaited_once_with("visible", {})
