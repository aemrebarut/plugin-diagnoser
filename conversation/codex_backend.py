"""Authenticated Codex CLI with only a private, run-scoped MCP connection."""

import asyncio
import json
import os
from pathlib import Path
import shutil
import signal
import sys
import tempfile


class ConversationError(RuntimeError):
    """Message can be included in host diagnostics."""


_DISABLED = (
    "apps", "plugins", "shell_tool", "unified_exec", "hooks", "code_mode",
    "code_mode_host", "browser_use", "browser_use_external", "computer_use",
    "in_app_browser", "image_generation", "multi_agent", "goals", "memories",
    "remote_plugin", "workspace_dependencies", "skill_mcp_dependency_install",
)
_BRIDGE = Path(__file__).resolve().with_name("stdio_bridge.py")


async def _exec(directory, instructions, prompt, mcp_config="{}"):
    executable = shutil.which("codex")
    if not executable:
        raise ConversationError("Install Codex CLI and run codex login on the host.")
    directory = Path(directory)
    system_prompt = directory / "instructions.txt"
    system_prompt.write_text(instructions)
    answer = directory / "reply.txt"
    flags = [flag for feature in _DISABLED for flag in ("--disable", feature)]
    settings = {
        "model_provider": '"openai"', "approval_policy": '"never"', "web_search": '"disabled"',
        "project_doc_max_bytes": "0", "model_reasoning_effort": '"low"',
        "mcp_servers": mcp_config, "model_instructions_file": json.dumps(str(system_prompt)),
    }
    for key, value in settings.items():
        flags.extend(["-c", f"{key}={value}"])
    if model := os.environ.get("PD_CODEX_MODEL"):
        flags.extend(["--model", model])
    env = {k: os.environ[k] for k in ("HOME", "PATH", "CODEX_HOME", "TMPDIR", "LANG") if k in os.environ}
    proc = await asyncio.create_subprocess_exec(
        executable, "exec", "--ephemeral", "--ignore-user-config", "--ignore-rules",
        "--sandbox", "read-only", "--skip-git-repo-check", *flags,
        "--output-last-message", str(answer), "-", cwd=directory, env=env,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL, start_new_session=True,
    )
    try:
        await proc.communicate(prompt.encode())
    finally:
        if proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await proc.wait()
    if proc.returncode or not answer.is_file():
        raise ConversationError("Codex turn failed. Check codex login status, CLI version and model availability on the host.")
    return answer.read_text().strip()


async def assignment(task):
    with tempfile.TemporaryDirectory(prefix="pd-worker-") as directory:
        return await _exec(directory, "You are an independent worker for a disposable plugin session. "
                           "Complete only the supplied assignment. Return its requested compact result. "
                           "You have no tools or access to the parent chat.", task)


async def _serve(reader, writer, tools, call):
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
                result = {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "disposable", "version": "1"},
                }
            elif method == "tools/list":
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


async def complete(history, tools, call, instructions):
    # Short socket path also works on macOS (104-byte sockaddr_un.sun_path).
    with tempfile.TemporaryDirectory(prefix="pd-chat-", dir="/tmp") as directory:
        sock = str(Path(directory) / "mcp.sock")
        active = set()

        def connected(reader, writer):
            active.add(asyncio.create_task(_serve(reader, writer, tools, call)))

        server = await asyncio.start_unix_server(connected, path=sock, limit=4 * 1024 * 1024)
        child_args = json.dumps(["-I", str(_BRIDGE), sock])
        config = ("{disposable={command=" + json.dumps(sys.executable) + ",args=" + child_args
                  + ',required=true,tool_timeout_sec=240,default_tools_approval_mode="approve"}}')
        try:
            async with server:
                return await _exec(directory, instructions, json.dumps({"conversation": history}, ensure_ascii=False), config)
        finally:
            for task in active:
                task.cancel()
            await asyncio.gather(*active, return_exceptions=True)
