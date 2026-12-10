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


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_duplicate_delivery_new_message_only_and_close(self):
        from .agent import Session
        session = Session()
        session._parent = AsyncMock()
        session._parent.complete.side_effect = ["One.", "Two."]
        user = {"role": "user", "content": "First"}
        followup = {"role": "user", "content": "Panel receipt"}
        callback = AsyncMock()
        self.assertEqual(await session([user], [], callback, callback), "One.")
        self.assertEqual(await session([user], [], callback, callback), "One.")
        await session([user, {"role": "assistant", "content": "One."}, followup], [], callback, callback)
        self.assertEqual([a.args[0] for a in session._parent.complete.await_args_list], [[user], [followup]])
        await session.aclose()
        with self.assertRaisesRegex(RuntimeError, "closed"):
            await session([user], [], callback, callback)

    async def test_wrong_provider_thread_is_rejected(self):
        from collections import deque
        from .thread import Parent
        parent = Parent()
        parent.thread_id, parent.tools = "our-thread", []
        parent.rpc = AsyncMock()
        parent.rpc.request.return_value = {"turn": {"id": "turn"}}
        parent.rpc.events = deque([{"method": "turn/started",
                                    "params": {"turn": {"id": "turn"}, "threadId": "foreign-thread"}}])
        with self.assertRaisesRegex(RuntimeError, "thread ID mismatch"):
            await parent.complete([{"role": "user", "content": "Panel"}], [], AsyncMock(), "", AsyncMock())
        self.assertFalse(parent.ready.is_set())

    async def test_missed_refill_emits_diagnostic_without_synthetic_call(self):
        target = AsyncMock(side_effect=[batch(), {"content": [{"type": "text", "text":
            "Generated 3 candidates. The board is ready. In this same turn call taste.feedBatch with version 1, "
            "sessionId s and groupId g. Delegate the returned assignments."}]}])
        emit = AsyncMock()

        async def model(history, tools, dispatch, instructions, observe):
            await dispatch("taste.batch", {"sessionId": "s", "batchId": "b"})
            delegated = await dispatch("delegate_assignments", {})
            submit = json.loads(delegated["content"][0]["text"])
            await dispatch(submit["tool"], submit["arguments"])
            return "First board ready."

        tools = [{"name": name, "inputSchema": {}} for name in
                 ("taste.batch", "taste.submitBatch", "taste.feedBatch", "taste.submitFeed")]
        await run_turn([], tools, target, emit, complete=model,
                       assignment=AsyncMock(side_effect=['{"name":"Pear"}', '{"c":4}']))
        self.assertEqual([a.args[0] for a in target.await_args_list], ["taste.batch", "taste.submitBatch"])
        missing = next(data for k, data in [e.args for e in emit.await_args_list] if k == "assistant.continuation.missing")
        self.assertEqual((missing["expected"], missing["route"]), ("taste.feedBatch", {"sessionId": "s", "groupId": "g"}))

    async def test_disposal_cancels_active_turn(self):
        import asyncio
        from .agent import Session
        session = Session()
        entered = asyncio.Event()

        async def pending(*args):
            entered.set()
            await asyncio.Event().wait()

        session._parent = AsyncMock()
        session._parent.complete.side_effect = pending
        turn = asyncio.create_task(session([{"role": "user", "content": "Open"}], [], AsyncMock(), AsyncMock()))
        await entered.wait()
        await asyncio.wait_for(session.aclose(), 2)
        self.assertTrue(turn.cancelled())
        session._parent.close.assert_awaited()


class ParentCommentaryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from collections import deque
        from .thread import Parent
        self.parent = Parent()
        self.parent.thread_id, self.parent.tools = "thread", []
        self.parent.rpc = AsyncMock()
        self.parent.rpc.request.return_value = {"turn": {"id": "turn"}}
        self.parent.rpc.events = deque()
        self.observe = AsyncMock()
        self.start = {"method": "turn/started", "params": {"threadId": "thread", "turn": {"id": "turn"}}}

    def item(self, item_id, text, *, phase="commentary", kind="agentMessage", thread="thread", turn="turn", **extra):
        return {"method": "item/completed", "params": {"threadId": thread, "turnId": turn,
                "item": {"type": kind, "id": item_id, "phase": phase, "text": text, **extra}}}

    async def respond(self):
        return await self.parent.complete([{"role": "user", "content": "Open"}], [], AsyncMock(), "", self.observe)

    async def test_public_completed_commentary_once_per_item_then_separate_final(self):
        first = self.item("one", "Opening.", memoryCitation={"extra": "private metadata"})
        self.parent.rpc.events.extend([
            self.item("early", "Before turn confirmation"), self.start,
            {**first, "method": "item/started"}, first, first,
            self.item("two", "Opening."),  # Same text can belong to a distinct item.
            self.item("r", "Private", kind="reasoning"),
            self.item("h", "Hidden", moderation={"display": {"mode": "hide"}}),
            self.item("b", "Blocked", moderation={"display": {"mode": "block"}}),
            self.item("f", "Ready.", phase="final_answer"),
            {"method": "turn/completed", "params": {"threadId": "thread", "turn": {"id": "turn", "status": "completed"}}},
        ])
        self.assertEqual(await self.respond(), "Ready.")
        events = [entry.args for entry in self.observe.await_args_list]
        self.assertEqual([kind for kind, _ in events], ["assistant.provider.turn_started",
                         "assistant.commentary", "assistant.commentary", "assistant.provider.turn_completed"])
        self.assertEqual([data for kind, data in events if kind == "assistant.commentary"], [{"text": "Opening."}] * 2)

    async def test_foreign_thread_or_turn_commentary_fails_before_publication(self):
        from .codex_backend import ConversationError
        for scope in ({"thread": "other"}, {"turn": "other"}):
            with self.subTest(scope=scope):
                self.observe.reset_mock()
                self.parent.rpc.events.extend([self.start, self.item("one", "Other run", **scope)])
                with self.assertRaisesRegex(ConversationError, "ID mismatch"):
                    await self.respond()
                self.assertEqual([entry.args[0] for entry in self.observe.await_args_list], ["assistant.provider.turn_started"])


class ModelSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_successful_delivery_only_replays_its_original_selection(self):
        from .agent import Session
        session = Session()
        session._parent = AsyncMock()
        session._parent.complete.return_value = "Ready."
        history = [{"role": "user", "content": "Open"}]
        arguments = (history, [], AsyncMock(), AsyncMock())
        try:
            self.assertEqual(await session(*arguments, model="a"), "Ready.")
            self.assertEqual(await session(*arguments, model="a"), "Ready.")
            with self.assertRaisesRegex(ValueError, "different model"):
                await session(*arguments, model="b")
            self.assertEqual(session._parent.complete.await_count, 1)
            self.assertEqual(session._parent.complete.await_args.kwargs, {"model": "a"})
        finally:
            await session.aclose()
