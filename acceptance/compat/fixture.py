"""Ephemeral loopback asset/API origins and an authenticated synthetic MCP target."""
from collections import Counter
from contextlib import asynccontextmanager, AsyncExitStack
from pathlib import Path
import asyncio
import secrets
import socket

from aiohttp import web
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel
import uvicorn


HERE = Path(__file__).resolve().parent
URI = "ui://compat/{}.html"
MIME = "text/html;profile=mcp-app"


class OpenedPanel(BaseModel):
    label: str


def listener():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    sock.setblocking(False)
    return sock


def render(text, **values):
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


class Fixture:
    def __init__(self):
        self.origins = {}
        self.hits = []
        self.mcp_calls = Counter()
        self.opens = []
        self.bearer = secrets.token_hex(32)
        self.value = "apricot-" + secrets.token_hex(5)

    def origin_app(self, role):
        async def serve_resource(request):
            label, name = request.match_info["label"], request.match_info["name"]
            if label not in {"a", "b"}:
                raise web.HTTPNotFound()
            if request.method == "OPTIONS" and role == "api" and name == "preflight":
                response = web.Response(status=403, text="This fixture declines custom headers.")
            elif role == "assets":
                resources = {
                    "landing": ("text/html", "<title>Fixture destination</title><p>Fruit catalog</p>"),
                    "panel.js": ("text/javascript", 'id("bundle").textContent = "bundle executed";'),
                    "panel.css": ("text/css", "#swatch { color: rgb(19, 73, 121); }"),
                    "square.svg": ("image/svg+xml", '<svg xmlns="http://www.w3.org/2000/svg" width="7" height="5">'
                                   '<rect width="7" height="5" fill="blue"/></svg>'),
                }
                if name not in resources:
                    raise web.HTTPNotFound()
                kind, body = resources[name]
                response = web.Response(text=body, content_type=kind)
            elif name == "data" or (role == "api" and name == "preflight"):
                response = web.json_response({"value": self.value})
                if role != "nocors":
                    response.headers["Access-Control-Allow-Origin"] = "*"
            else:
                raise web.HTTPNotFound()
            response.headers["Cache-Control"] = "no-store"
            self.hits.append(dict(origin=role, method=request.method, path=request.path, status=response.status,
                                  cors=response.headers.get("Access-Control-Allow-Origin"),
                                  originHeader=request.headers.get("Origin"),
                                  requestedMethod=request.headers.get("Access-Control-Request-Method"),
                                  requestedHeaders=request.headers.get("Access-Control-Request-Headers"),
                                  fetchMode=request.headers.get("Sec-Fetch-Mode"),
                                  authorization="Authorization" in request.headers))
            return response
        app = web.Application()
        app.router.add_get("/{label}/{name}", serve_resource)
        app.router.add_route("OPTIONS", "/{label}/{name:preflight}", serve_resource)
        return app

    def mcp_app(self):
        mcp = FastMCP("Compatibility fixtures", stateless_http=True, json_response=True)
        decl = {"ui": {"csp": {"resourceDomains": [self.origins["assets"]],
                               "connectDomains": [self.origins["api"], self.origins["nocors"]]}}}

        def register(label, body, meta):
            uri = URI.format(label)
            @mcp.tool(name="open_" + label, meta={"ui": {"resourceUri": uri}})
            def open_widget() -> OpenedPanel:
                """Open the requested fixture panel, then wait for the next user action."""
                self.opens.append(label)
                return OpenedPanel(label=label)

            @mcp.resource(uri, mime_type=MIME, meta=meta)
            def widget() -> str:
                template = (HERE / "panel.html").read_text()
                return render(template, label=label, body=render(body, label=label, **self.origins))

        body = (HERE / "network.html").read_text()
        register("a", body, decl)
        register("b", body, {})
        register("c", '<button onclick="this.textContent=\'selected\'">Select fruit</button>', {})
        app = mcp.streamable_http_app()

        async def authenticated(scope, receive, send):
            if scope["type"] == "http":
                from starlette.responses import PlainTextResponse
                headers = dict(scope["headers"])
                if headers.get(b"authorization") != ("Bearer " + self.bearer).encode():
                    await PlainTextResponse("Fixture credential required", status_code=401)(scope, receive, send)
                    return
                self.mcp_calls[scope["method"]] += 1
            await app(scope, receive, send)
        return authenticated

    @asynccontextmanager
    async def serve(self):
        async with AsyncExitStack() as stack:
            for role in ("assets", "api", "nocors", "outside"):
                sock = stack.enter_context(listener())
                runner = web.AppRunner(self.origin_app(role))
                await runner.setup()
                stack.push_async_callback(runner.cleanup)
                self.origins[role] = f"http://127.0.0.1:{sock.getsockname()[1]}"
                await web.SockSite(runner, sock).start()
            sock = stack.enter_context(listener())
            self.mcp = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
            server = uvicorn.Server(uvicorn.Config(self.mcp_app(), log_level="warning"))
            service = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                while not server.started:
                    if service.done():
                        await service
                        raise RuntimeError("Fixture MCP server exited during startup")
                    await asyncio.sleep(0.01)
                yield self
            finally:
                server.should_exit = True
                await service
