"""Server-side MCP target. Construct one Target per host run, then await aclose()."""
import asyncio
from datetime import timedelta
from email.message import Message
import json
import os
from pathlib import Path
import re
from uuid import uuid4

import httpx
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from pydantic import AnyUrl

MIME = "text/html;profile=mcp-app"


class TargetError(ValueError):
    """Actionable diagnostic suitable for a run report."""


def _error(step, exc):
    leaves = []
    pending = [exc]
    while pending:
        item = pending.pop()
        if isinstance(item, BaseExceptionGroup):
            pending.extend(item.exceptions)
        else:
            leaves.append(item)
    for item in leaves:
        if isinstance(item, TargetError):
            return item
        if isinstance(item, httpx.HTTPStatusError):
            code = item.response.status_code
            hint = "check test bearer and scope" if code in (401, 403) else "check the Streamable HTTP route"
            return TargetError(f"{step}: HTTP {code}; {hint}.")
        if isinstance(item, McpError):
            return TargetError(f"{step}: MCP error {item.error.code}; inspect the target's private log.")
    return TargetError(f"{step}: check the test endpoint, transport and target log.")


class _AppsSession(ClientSession):
    async def send_request(self, request, *args, **kwargs):
        # MCP SDK 1.x exposes no extension-capabilities argument on initialize().
        if isinstance(request.root, types.InitializeRequest):
            request.root.params.capabilities.extensions = {
                "io.modelcontextprotocol/ui": {"mimeTypes": [MIME]}
            }
        return await super().send_request(request, *args, **kwargs)


def widget_uri(tool):
    meta = tool.get("_meta") or {}
    ui = meta.get("ui") or {}
    if not isinstance(ui, dict):
        return None
    visibility = ui.get("visibility", ["model", "app"])
    if not isinstance(visibility, list) or "model" not in visibility:
        return None
    uri = ui.get("resourceUri") or meta.get("ui/resourceUri") or meta.get("openai/outputTemplate")
    return uri if isinstance(uri, str) and uri.startswith("ui://") else None


class Target:
    @classmethod
    def from_file(cls, path):
        try:
            scenario = json.loads(Path(path).read_text(encoding="utf-8"))
            connection = scenario["connection"]
            opener = scenario["open"]
            if not isinstance(opener["name"], str) or not opener["name"] or not isinstance(opener["arguments"], dict):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            raise TargetError("scenario: supply JSON with connection, open.name and open.arguments.") from None
        return cls(connection)

    def __init__(self, connection):
        try:
            raw = connection["url"]
            url = httpx.URL(raw)
            if (url.scheme not in {"http", "https"} or not url.host or
                    (url.scheme == "http" and url.host not in {"localhost", "127.0.0.1", "::1"}) or
                    url.userinfo or any(c in raw for c in ("?", "#", "@", "\\"))):
                raise ValueError
        except (ValueError, TypeError, KeyError, httpx.InvalidURL):
            raise TargetError("connection.url: use loopback HTTP or a test HTTPS endpoint without inline credentials, query or fragment.") from None
        self._url = str(url)
        self._bearer = None
        if "bearerEnv" in connection:
            key = connection["bearerEnv"]
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", key):
                raise TargetError("connection.bearerEnv: supply the server-side environment variable name.")
            self._bearer = os.environ.get(key)
            if not self._bearer or not all(33 <= ord(c) <= 126 for c in self._bearer):
                raise TargetError(f"authentication: export a valid test bearer in {key} in the host process.")
        self._thread = uuid4().hex
        self._worker = None
        self._ready = None
        self._stop = asyncio.Event()
        self._closed = False

    async def _serve(self):
        headers = {"Authorization": "Bearer " + self._bearer} if self._bearer else {}
        try:
            # The transport's anyio cancel scopes must enter and exit on the same task.
            async with httpx.AsyncClient(headers=headers, trust_env=False, timeout=20) as http:
                async with streamable_http_client(self._url, http_client=http) as (rx, tx, _):
                    async with _AppsSession(rx, tx, read_timeout_seconds=timedelta(seconds=20)) as session:
                        await session.initialize()
                        self._ready.set_result(session)
                        await self._stop.wait()
        except Exception as exc:
            if not self._ready.done():
                self._ready.set_exception(_error("initialize", exc))
            # An established session can also be closed by the server. In-flight SDK
            # requests fail on their streams; never silently replay a mutation.

    async def _session(self):
        if self._closed:
            raise TargetError("transport: this run's target has been closed.")
        if self._worker is None:
            self._ready = asyncio.get_running_loop().create_future()
            self._worker = asyncio.create_task(self._serve())
        session = await asyncio.shield(self._ready)
        if self._worker.done():
            raise TargetError("transport: target session ended. Inspect the target log.")
        return session

    def _checked(self, payload):
        # A misconfigured target could echo the credential in a tool result or HTML.
        if self._bearer and json.dumps(self._bearer)[1:-1] in json.dumps(payload):
            raise TargetError("target response: withheld because it included the configured bearer.")
        return payload

    async def tools(self):
        session = await self._session()
        result = []
        cursor = None
        seen = set()
        while True:
            try:
                page = await session.list_tools(params=types.PaginatedRequestParams(cursor=cursor))
            except Exception as exc:
                raise _error("tools/list", exc) from None
            result.extend(tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in page.tools)
            cursor = page.nextCursor
            if not cursor:
                return self._checked(result)
            if cursor in seen:
                raise TargetError("tools/list: target repeated its pagination cursor.")
            seen.add(cursor)

    async def call(self, name, arguments):
        session = await self._session()
        try:
            reply = await session.call_tool(name, arguments, meta={"openai/session": self._thread})
        except Exception as exc:
            raise _error(f"tools/call {name}", exc) from None
        return self._checked(reply.model_dump(mode="json", by_alias=True, exclude_none=True))

    async def read(self, uri):
        """Return widget HTML for callers that do not need resource metadata."""
        return (await self.read_widget(uri))["html"]

    async def read_widget(self, uri):
        """Read HTML and its matching contents item's MCP resource metadata together."""
        session = await self._session()
        try:
            resource = AnyUrl(uri)
            if resource.scheme != "ui":
                raise TargetError("resources/read: expected an advertised ui:// resource.")
            result = await session.read_resource(resource)
        except Exception as exc:
            raise _error("resources/read", exc) from None
        for part in result.contents:
            if part.uri == resource and isinstance(part, types.TextResourceContents) and part.text.strip():
                mime = Message()
                mime["content-type"] = part.mimeType or "application/octet-stream"
                if mime.get_content_type() in {"text/html", "text/html+skybridge"}:
                    return {"html": self._checked(part.text), "meta": self._checked(part.meta or {})}
        raise TargetError("resources/read: register nonempty HTML text at the tool's advertised URI.")

    async def aclose(self):
        self._closed = True
        self._stop.set()
        if self._worker is not None:
            await self._worker
