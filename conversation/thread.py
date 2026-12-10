"""One private Codex app-server and one in-memory provider thread for a host run."""

import asyncio
from collections import deque
import json
import os
import re
from pathlib import Path
import signal
import sys
import tempfile
from uuid import UUID

from . import codex_backend as codex
from .codex_backend import ConversationError


class ProviderTurnFailed(ConversationError):
    """The provider confirmed the exact turn failed; its live parent can continue."""


class Rpc:
    def __init__(self, proc):
        self.proc = proc
        self.sequence = 0
        self.events = deque()

    @classmethod
    async def start(cls, binary, directory, flags):
        env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "TMPDIR", "CODEX_HOME") if k in os.environ}
        proc = await asyncio.create_subprocess_exec(
            binary, "app-server", "--stdio", *flags, cwd=directory, env=env, start_new_session=True,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            limit=16 * 1024 * 1024,
        )
        rpc = cls(proc)
        try:
            await rpc.request("initialize", {"clientInfo": {"name": "plugin_diagnoser", "version": "1"},
                                             "capabilities": {"experimentalApi": True}})
            await rpc.send({"method": "initialized"})
        except BaseException:
            await rpc.close()
            raise
        return rpc

    async def send(self, message):
        self.proc.stdin.write((json.dumps(message) + "\n").encode())
        await self.proc.stdin.drain()

    async def read(self):
        raw = await self.proc.stdout.readline()
        if not raw:
            raise ConversationError("Codex parent process ended. This run cannot switch threads.")
        return json.loads(raw)

    async def request(self, method, params):
        self.sequence += 1
        await self.send({"id": self.sequence, "method": method, "params": params})
        while True:
            event = await self.read()
            if "method" in event:
                if "id" in event:
                    await self.deny(event)
                else:
                    self.events.append(event)
                continue
            if event.get("id") != self.sequence:
                raise ConversationError("Codex RPC response ID mismatch.")
            if "error" in event:
                raise ConversationError(f"Codex {method} failed (RPC {event['error'].get('code')}).")
            return event["result"]

    async def deny(self, event):
        await self.send({"id": event["id"], "error": {"code": -32601, "message": "Capability unavailable."}})

    async def close(self):
        if self.proc.returncode is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(self.proc.wait(), 3)
            except TimeoutError:
                os.killpg(self.proc.pid, signal.SIGKILL)
                await self.proc.wait()


async def picker_models():
    """Read the installed Codex provider's normal picker without creating a thread."""
    binary, _ = codex._executable()
    flags = [arg for feature in codex._DISABLED for arg in ("--disable", feature)]
    with tempfile.TemporaryDirectory(prefix="pd-models-") as directory:
        rpc = await Rpc.start(binary, directory, flags)
        try:
            options = {}
            params = {"modelProvider": "openai", "includeHidden": False}
            while True:
                page = await rpc.request("model/list", params)
                for item in page["data"]:
                    if not item["hidden"] and item["model"]:
                        options[item["model"]] = item["displayName"] or item["model"]
                if not page.get("nextCursor"):
                    return options
                params["cursor"] = page["nextCursor"]
        finally:
            await rpc.close()


class Parent:
    def __init__(self):
        self.temp = None
        self.rpc = None
        self.server = None
        self.connections = set()
        self.thread_id = None
        self.default_model = None
        self.tools = None
        self.call = None
        self.ready = None
        self.observe = None
        self.turns = 0

    async def _call(self, name, args):
        if self.call is None:
            raise ConversationError("Tool call outside active parent turn.")
        ready, call = self.ready, self.call
        await ready.wait()
        if call is not self.call:
            raise ConversationError("Tool call outlived its provider turn.")
        return await call(name, args)

    async def _observe(self, kind, data):
        if self.observe:
            await self.observe(kind, data)

    def _connect(self, reader, writer):
        self.connections.add(asyncio.create_task(codex._serve(reader, writer, self.tools, self._call, self._observe)))

    async def start(self, tools, instructions):
        self.temp = tempfile.TemporaryDirectory(prefix="pd-parent-", dir="/tmp")
        directory = self.temp.name
        self.tools = tools
        sock = str(Path(directory) / "mcp.sock")
        self.server = await asyncio.start_unix_server(self._connect, path=sock, limit=4 * 1024 * 1024)
        binary, version = codex._executable()
        flags = [arg for feature in (*codex._DISABLED, "mcp_lazy_stdio_startup", "mcp_connection_sharing")
                 for arg in ("--disable", feature)]
        settings = {
            "model_provider": '"openai"', "approval_policy": '"never"', "web_search": '"disabled"',
            "agents.enabled": "false", "default_permissions": '"disposable"',
            "permissions.disposable.filesystem": '{":workspace_roots"="read"}',
            "permissions.disposable.network.enabled": "false", "project_doc_max_bytes": "0",
            "model_reasoning_effort": '"low"', "notify": "[]",
        }
        for key, value in settings.items():
            flags.extend(["-c", f"{key}={value}"])
        # app-server has no --ignore-user-config flag. Read registered names before creating any
        # thread, disable each one at startup, and verify the new process's effective catalog.
        discovery = await Rpc.start(binary, directory, flags)
        try:
            config = (await discovery.request("config/read", {"includeLayers": False}))["config"]
            for name in config.get("mcp_servers", {}):
                if name == "disposable":
                    raise ConversationError("Private server name conflicts with a configured MCP server.")
                if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
                    raise ConversationError("Cannot isolate a locally configured MCP server name.")
                flags.extend(["-c", f"mcp_servers.{name}.enabled=false"])
        finally:
            await discovery.close()
        argv = json.dumps(["-I", str(codex._BRIDGE), sock])
        flags.extend(["-c", "mcp_servers.disposable={command=" + json.dumps(sys.executable) + ",args=" + argv
                             + ',required=true,tool_timeout_sec=240,default_tools_approval_mode="approve"}'])
        self.rpc = await Rpc.start(binary, directory, flags)
        config = (await self.rpc.request("config/read", {"includeLayers": False}))["config"]
        enabled = {n for n, spec in config.get("mcp_servers", {}).items() if spec.get("enabled", True)}
        if enabled != {"disposable"}:
            raise ConversationError("Refusing to start Codex: effective MCP server set differs from the run target.")
        params = {"cwd": directory, "ephemeral": True, "approvalPolicy": "never", "permissions": "disposable",
                  "modelProvider": "openai", "baseInstructions": instructions, "developerInstructions": instructions,
                  "selectedCapabilityRoots": [], "config": {"model_reasoning_effort": "low"}}
        if model := os.environ.get("PD_CODEX_MODEL"):
            params["model"] = model
        result = await self.rpc.request("thread/start", params)
        self.thread_id = str(UUID(result["thread"]["id"]))
        self.default_model = result["model"]
        if not result["thread"].get("ephemeral") or result["modelProvider"] != "openai":
            raise ConversationError("Codex parent did not confirm an ephemeral OpenAI thread.")
        await self._observe("assistant.backend.started", {"backend": "codex app-server", "cliVersion": version,
                            "model": result["model"], "providerThreadId": self.thread_id,
                            "ephemeral": True, "mcpServers": sorted(enabled)})

    async def complete(self, messages, tools, call, instructions, observe, *, model=""):
        self.call, self.observe, self.ready = call, observe, asyncio.Event()
        try:
            if not self.rpc:
                await self.start(tools, instructions)
            elif tools != self.tools:
                raise ConversationError("Run tool catalog changed during the active provider thread.")
            text = messages[-1]["content"]
            # A turn override can stick in Codex. Explicitly restore the model the
            # provider resolved at thread creation when the host default is selected.
            req = {"threadId": self.thread_id, "model": model or self.default_model,
                   "input": [{"type": "text", "text": text, "text_elements": []}]}
            started = await self.rpc.request("turn/start", req)
            turn_id = started["turn"]["id"]
            receipt = {"providerThreadId": self.thread_id, "providerTurnId": turn_id,
                       "turnNumber": self.turns + 1, "newMessages": 1, "requestedModel": req["model"]}
            final = None
            confirmed = False
            commentary_ids = set()
            while True:
                event = self.rpc.events.popleft() if self.rpc.events else await self.rpc.read()
                if "id" in event:
                    await self.rpc.deny(event)
                    continue
                kind, data = event.get("method"), event.get("params", {})
                if "threadId" in data and data["threadId"] != self.thread_id:
                    raise ConversationError("Codex provider thread ID mismatch.")
                if kind not in {"turn/started", "item/completed", "turn/completed"}:
                    continue
                seen_turn = data["turnId"] if kind == "item/completed" else data["turn"]["id"]
                if data.get("threadId") != self.thread_id or seen_turn != turn_id:
                    raise ConversationError("Codex provider turn or thread ID mismatch.")
                if kind == "turn/started":
                    confirmed = True
                    self.ready.set()
                    await observe("assistant.provider.turn_started", receipt)
                elif kind == "item/completed":
                    item = data["item"]
                    if item["type"] != "agentMessage":
                        continue
                    moderation = item.get("moderation") or {}
                    display = moderation.get("display")
                    if display is not None and display.get("mode") != "show":
                        continue
                    if display is None and moderation.get("moderated"):
                        continue
                    phase = item.get("phase")
                    if phase == "commentary":
                        item_id, text = item.get("id"), item.get("text")
                        if (confirmed and isinstance(item_id, str) and item_id and item_id not in commentary_ids
                                and isinstance(text, str) and text.strip()):
                            commentary_ids.add(item_id)
                            await observe("assistant.commentary", {"text": text})
                    elif phase in (None, "partial_answer", "final_answer"):
                        final = item["text"]
                else:
                    if not confirmed:
                        raise ConversationError("Provider completed a turn without confirming its start.")
                    self.turns += 1
                    if data["turn"]["status"] != "completed" or not final:
                        reason = codex._failure(json.dumps(data["turn"].get("error")).encode())
                        await observe("assistant.provider.turn_failed", {**receipt, "reason": str(reason)})
                        raise ProviderTurnFailed(str(reason))
                    await observe("assistant.provider.turn_completed", receipt)
                    return final
        finally:
            self.call = self.observe = None

    async def close(self):
        if self.rpc:
            await self.rpc.close()
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        for task in self.connections:
            task.cancel()
        await asyncio.gather(*self.connections, return_exceptions=True)
        if self.temp:
            self.temp.cleanup()
