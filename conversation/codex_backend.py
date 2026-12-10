"""Authenticated Codex CLI with only a private, run-scoped MCP connection."""

import asyncio
from functools import lru_cache
import json
import os
import re
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile


class ConversationError(RuntimeError):
    """Message can be included in host diagnostics."""


class RateLimited(ConversationError):
    pass


@lru_cache(maxsize=4)
def _version(executable):
    reply = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=5)
    match = re.fullmatch(r"codex-cli (\d+\.\d+\.\d+)(?:[-+][\w.-]+)?\s*", reply.stdout)
    return match[1] if reply.returncode == 0 and match else "unknown"


def _executable():
    configured = os.environ.get("PD_CODEX_BIN")
    candidates = [shutil.which(configured)] if configured else (
        shutil.which("codex", path=directory) for directory in os.get_exec_path()
    )
    for path in candidates:
        if path:
            version = _version(path)
            if version != "unknown" and tuple(map(int, version.split("."))) >= (0, 175, 0):
                return path, version
    raise ConversationError("Codex CLI 0.175.0+ is required for the isolated tool runtime. "
                            "Set PD_CODEX_BIN to the authenticated CLI executable.")


def _failure(output):
    # Never include provider bodies, prompt text, or MCP logs in public events.
    if b"429 Too Many Requests" in output or b"rate_limit_exceeded" in output:
        return RateLimited("Model provider rate-limited this request (HTTP 429).")
    if b"model_not_found" in output:
        return ConversationError("Model is unavailable for this Codex login.")
    if b"code-mode host is disabled" in output:
        return ConversationError("Codex could not route calls because its code-mode host was disabled.")
    if b"401 Unauthorized" in output or b"not_logged_in" in output:
        return ConversationError("Codex login is required in the host process.")
    return ConversationError("Codex turn failed. Check host login, CLI version and model availability.")


_DISABLED = (
    "apps", "plugins", "shell_tool", "unified_exec", "hooks", "code_mode",
    "browser_use", "browser_use_external", "computer_use",
    "in_app_browser", "image_generation", "multi_agent", "multi_agent_v2", "goals", "memories",
    "remote_plugin", "workspace_dependencies", "skill_mcp_dependency_install",
)
_BRIDGE = Path(__file__).resolve().with_name("stdio_bridge.py")


async def _exec(directory, instructions, prompt, mcp_config="{}", observe=None, schema=None):
    executable, version = _executable()
    if observe:
        await observe("assistant.backend.started", {"backend": "codex exec", "cliVersion": version,
                      "model": os.environ.get("PD_CODEX_MODEL", "CLI default"), "provider": "openai",
                      "userConfig": False, "connectedApps": False, "mcpServer": "disposable"})
    directory = Path(directory)
    system_prompt = directory / "instructions.txt"
    system_prompt.write_text(instructions)
    answer = directory / "reply.txt"
    flags = [flag for feature in _DISABLED for flag in ("--disable", feature)]
    settings = {
        "model_provider": '"openai"', "approval_policy": '"never"', "web_search": '"disabled"',
        "default_permissions": '"disposable"',
        "permissions.disposable.filesystem": '{":workspace_roots"="read"}',
        "permissions.disposable.network.enabled": "false",
        "project_doc_max_bytes": "0", "model_reasoning_effort": '"low"',
        "mcp_servers": mcp_config, "model_instructions_file": json.dumps(str(system_prompt)),
    }
    settings["agents.enabled"] = "false"
    flags.extend(["--disable", "mcp_lazy_stdio_startup"])
    if schema:
        schema_file = directory / "output-schema.json"
        schema_file.write_text(json.dumps(schema))
        flags.extend(["--output-schema", str(schema_file)])
    for key, value in settings.items():
        flags.extend(["-c", f"{key}={value}"])
    if model := os.environ.get("PD_CODEX_MODEL"):
        flags.extend(["--model", model])
    env = {k: os.environ[k] for k in ("HOME", "PATH", "CODEX_HOME", "TMPDIR", "LANG") if k in os.environ}
    proc = await asyncio.create_subprocess_exec(
        executable, "exec", "--ephemeral", "--ignore-user-config", "--ignore-rules",
        "--json", "--skip-git-repo-check", *flags,
        "--output-last-message", str(answer), "-", cwd=directory, env=env,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, start_new_session=True,
    )
    try:
        out, err = await proc.communicate(prompt.encode())
    finally:
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await proc.wait()
    if proc.returncode or not answer.is_file():
        raise _failure(out + err)
    return answer.read_text().strip()


async def assignment(task, schema):
    with tempfile.TemporaryDirectory(prefix="pd-worker-") as directory:
        instructions = ("You are an independent worker for a disposable plugin session. "
                        "Complete only the supplied assignment. Return its requested compact result. "
                        "Use no tools. You cannot access the parent chat or target.")
        return await _exec(directory, instructions, task, schema=schema)


async def _serve(reader, writer, tools, call, observe):
    """The SDK's newline-delimited stdio transport, forwarded over a private socket."""
    try:
        while raw := await reader.readline():
            request = json.loads(raw)
            if "id" not in request:
                continue
            method = request.get("method")
            params = request.get("params", {})
            reply = {"jsonrpc": "2.0", "id": request["id"]}
            if method == "initialize":
                await observe("assistant.mcp.initialize", {"protocolVersion": "2025-06-18"})
                result = {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "disposable", "version": "1"},
                }
            elif method == "tools/list":
                await observe("assistant.mcp.tools_list", {"names": [t["name"] for t in tools]})
                result = {"tools": tools}
            elif method == "tools/call":
                result = await call(params.get("name"), params.get("arguments", {}))
            elif method == "ping":
                result = {}
            else:
                reply["error"] = {"code": -32601, "message": "Unknown method"}
            if "error" not in reply:
                reply["result"] = result
            writer.write((json.dumps(reply) + "\n").encode())
            await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


async def complete(history, tools, call, instructions, observe):
    # Short socket path also works on macOS (104-byte sockaddr_un.sun_path).
    with tempfile.TemporaryDirectory(prefix="pd-chat-", dir="/tmp") as directory:
        sock = str(Path(directory) / "mcp.sock")
        active = set()

        def connected(reader, writer):
            active.add(asyncio.create_task(_serve(reader, writer, tools, call, observe)))

        server = await asyncio.start_unix_server(connected, path=sock, limit=4 * 1024 * 1024)
        child_args = json.dumps(["-I", str(_BRIDGE), sock])
        config = ("{disposable={command=" + json.dumps(sys.executable) + ",args=" + child_args
                  + ',required=true,tool_timeout_sec=240,default_tools_approval_mode="approve"}}')
        try:
            async with server:
                return await _exec(directory, instructions, json.dumps({"conversation": history}, ensure_ascii=False), config, observe)
        finally:
            for task in active:
                task.cancel()
            await asyncio.gather(*active, return_exceptions=True)
