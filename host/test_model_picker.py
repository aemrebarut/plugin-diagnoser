"""Exercise selection, queue ordering, and panel inheritance against a private HTTP host."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import TestClient, TestServer

from .__main__ import make_app


class PickerTests(unittest.IsolatedAsyncioTestCase):
    async def test_requests_snapshot_model_and_keep_selection_per_run(self):
        target = AsyncMock()
        target.tools.return_value = [{"name": "open", "_meta": {"ui": {"resourceUri": "ui://board"}}}]
        target.call.return_value = {"content": []}
        target.read_widget.return_value = {"html": "<p>Board</p>", "meta": {}}
        blocked, release = asyncio.Event(), asyncio.Event()
        received = []

        async def respond(history, tools, call, emit, *, model=""):
            text = history[-1]["content"]
            received.append((text, model))
            if text == "open":
                await call("open", {})
                blocked.set()
                await release.wait()
            return "Ready."

        with TemporaryDirectory() as directory:
            path = Path(directory, "picker.json")
            path.write_text('{"open":{"name":"open"}}')
            args = SimpleNamespace(scenario=path, port=0, stylesheet=None)
            with (patch("onboarding.target.Target.from_file", return_value=target),
                  patch("conversation.agent.Session", return_value=respond),
                  patch("conversation.thread.picker_models", new=AsyncMock(return_value={"a": "Alpha", "b": "Beta"}))):
                server = TestServer(make_app(args))
                async with TestClient(server) as client:
                    args.port = server.port

                    async def new_run():
                        response = await client.post("/runs", json={"scenario": "picker", "request": "test"})
                        self.assertEqual(response.status, 201)
                        return "/runs/" + (await response.json())["runId"]

                    run, other = await new_run(), await new_run()
                    async def state(prefix):
                        return await (await client.get(prefix + "/state")).json()

                    self.assertEqual((await state(run))["modelOptions"], [
                        {"id": "", "label": "Host default"}, {"id": "a", "label": "Alpha"}, {"id": "b", "label": "Beta"}])
                    post = run + "/messages"
                    self.assertEqual((await client.post(post, json={"content": "open", "model": "a"})).status, 202)
                    await asyncio.wait_for(blocked.wait(), 2)
                    receipt = await client.post(run + "/bridge", json={"method": "ui/message", "params": {
                        "role": "user", "content": [{"type": "text", "text": "panel"}]}})
                    self.assertEqual((await receipt.json())["result"], {})
                    for text, selection in (("switch", {"model": "b"}), ("inherited", {})):
                        self.assertEqual((await client.post(post, json={"content": text, **selection})).status, 202)
                    for invalid in ("bogus", None, {}):
                        self.assertEqual((await client.post(post, json={"content": "reject", "model": invalid})).status, 400)
                    self.assertEqual((await state(run))["selectedModel"], "b")
                    self.assertEqual((await state(other))["selectedModel"], "")
                    self.assertEqual((await client.post(post, json={"content": "reset", "model": ""})).status, 202)
                    self.assertEqual((await state(run))["selectedModel"], "")
                    release.set()
                    async with asyncio.timeout(2):
                        while len(received) < 5:
                            await asyncio.sleep(.01)
                    self.assertEqual(received, [("open", "a"), ("panel", "a"), ("switch", "b"),
                                                ("inherited", "b"), ("reset", "")])
