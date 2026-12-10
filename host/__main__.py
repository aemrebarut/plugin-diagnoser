"""Loopback HTTP host. Start with python -m host --scenario path/to/scenario.json."""
import argparse
import asyncio
import json
import logging
from pathlib import Path

from aiohttp import web

from .run import Run
from .widget_policy import widget_csp

STATIC = Path(__file__).with_name("static")
SHELL_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
             "font-src 'self'; frame-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")


def make_app(args):
    config = json.loads(args.scenario.read_text()) if args.scenario else {}
    scenario_name = config.get("name") or (args.scenario.stem if args.scenario else "handoff")
    if args.scenario:
        from onboarding.target import Target
        from conversation.agent import Session
    else:
        Session = None
    # Serve matching shell and bridge code for the lifetime of this host process.
    shell = (STATIC / "index.html").read_bytes()
    script = (STATIC / "host.js").read_bytes()
    runs = {}
    models = {}

    async def load_models(app):
        if Session is not None:
            from conversation.thread import picker_models
            try:
                models.update(await asyncio.wait_for(picker_models(), timeout=10))
            except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
                logging.getLogger(__name__).warning("Codex model list unavailable (%s); using host default.",
                                                    type(exc).__name__)

    @web.middleware
    async def local(request, handler):
        authority = request.host
        if authority not in {f"127.0.0.1:{args.port}", f"localhost:{args.port}"}:
            raise web.HTTPForbidden()
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("Origin", "http://" + authority) != "http://" + authority:
                raise web.HTTPForbidden()
            if request.method == "POST" and request.content_type != "application/json":
                raise web.HTTPUnsupportedMediaType()
        try:
            response = await handler(request)
        except (KeyError, TypeError, ValueError) as exc:
            run = runs.get(request.match_info.get("id"))
            response = web.json_response({"error": run.scrub(str(exc)) if run else "Invalid request"}, status=400)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Referrer-Policy": "no-referrer"})
        return response

    app = web.Application(middlewares=[local], client_max_size=2 * 1024 * 1024)

    def get(request):
        run = runs.get(request.match_info["id"])
        if run is None:
            raise web.HTTPNotFound(text="Unknown or disposed run")
        return run

    async def create(request):
        body = await request.json()
        if not isinstance(body, dict) or body.get("scenario") != scenario_name:
            return web.json_response({"error": "Unknown scenario", "available": scenario_name}, status=400)
        prompt = body.get("request")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("request must contain text")
        run = Run(scenario_name, prompt, None, Session() if Session else None, config, models=models)
        if args.scenario:
            try:
                run.target = Target.from_file(args.scenario)
                run.tools = {item["name"]: item for item in await run.target.tools()}
                if config.get("open", {}).get("name") not in run.tools:
                    raise ValueError("Configured opening tool was not discovered")
                run.record("target.discovered", {"tools": list(run.tools), "open": config["open"]["name"]})
            except Exception as exc:
                run.state = "failed"
                run.tools = {}
                run.record("target.error", {"message": str(exc)})
        runs[run.id] = run
        return web.json_response({"runId": run.id, "url": f"http://{request.host}/runs/{run.id}",
                                  "state": run.state}, status=201)

    async def page(request):
        get(request)
        return web.Response(body=shell, content_type="text/html",
                            headers={"Content-Security-Policy": SHELL_CSP})

    async def static(request):
        name = request.match_info["file"]
        if name == "host.js":
            return web.Response(body=script, content_type="text/javascript")
        if name not in {"mock.css", "conversation.css"}:
            raise web.HTTPNotFound()
        path = (args.stylesheet if name == "mock.css" else None) or STATIC / name
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.Response(body=path.read_bytes(), content_type="text/css")

    async def events(request):
        return web.json_response(get(request).events)

    async def state(request):
        run = get(request)
        after = max(0, int(request.query.get("after", 0)))
        # Keep polling traffic proportional to new activity. Full receipts live at /events.
        rows = []
        for event in run.events[after:]:
            data = event["data"]
            keys = ("role", "content", "source", "method", "name", "caller", "message", "isError", "uri", "userMessageSeq")
            details = {key: data[key] for key in keys if key in data}
            if event["kind"] == "assistant.commentary":
                details["text"] = data["text"]
            elif event["kind"].startswith("assistant.delegation."):
                details.update({key: data[key] for key in ("count", "ok") if key in data})
            elif data.get("caller") == "assistant" and event["kind"].startswith("tool."):
                details.update({key: data[key] for key in ("arguments", "callSeq") if key in data})
                if "result" in data:
                    result = data["result"]
                    details["result"] = {key: result[key] for key in ("content", "structuredContent") if key in result}
            rows.append({**event, "data": details})
        # Reopening a page restores its most recent view. A mounted page receives every
        # publication since its cursor, even when two tool calls finish between polls.
        panels = [p for p in run.panels if p["revision"] > after] if after else run.panels[-1:]
        return web.json_response({"runId": run.id, "scenario": run.scenario, "request": run.request,
                                  "modelOptions": [{"id": key, "label": label} for key, label in run.models.items()],
                                  "selectedModel": run.selected_model,
                                  "state": run.state, "handoffOnly": run.respond is None, "events": rows,
                                  "panels": panels})

    async def message(request):
        run = get(request)
        body = await request.json()
        content = body.get("content") if isinstance(body, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Message must contain text")
        if run.respond and not run.tools:
            return web.json_response({"error": "Target discovery failed; see the timeline."}, status=409)
        run.enqueue(content, "composer", model=body.get("model", run.selected_model))
        return web.json_response({"accepted": True}, status=202)

    async def widget(request):
        run = get(request)
        resource = run.resources.get(request.query.get("uri"))
        if resource is None:
            raise web.HTTPNotFound()
        return web.Response(text=resource["html"], content_type="text/html",
                            headers={"Content-Security-Policy": widget_csp(resource["meta"])})

    async def bridge(request):
        run = get(request)
        msg = await request.json()
        method = msg["method"]
        params = msg.get("params", {})
        req = run.record("bridge.request", {"method": method, "id": msg.get("id"), "params": params})
        receipt = {"method": method, "requestSeq": req["seq"], "id": msg.get("id")}
        try:
            if not run.panels:
                raise ValueError("Run has no active panel")
            if method == "ui/initialize":
                result = {"protocolVersion": "2026-01-26", "hostInfo": {"name": "Plugin Diagnoser", "version": "1"},
                          "hostCapabilities": {"serverTools": {}, "message": {"text": {}}},
                          "hostContext": {"theme": "light", "locale": "en-US", "displayMode": "inline"}}
            elif method == "ui/notifications/initialized":
                run.record("widget.ready", {"uri": run.panels[-1]["uri"]})
                return web.json_response({})
            elif method == "tools/call":
                result = await run.call(params["name"], params.get("arguments", {}), "widget")
            elif method == "ui/message":
                options = params.get("_meta", {}).get("openai/message", {})
                if params.get("role", "user") != "user" or options.get("target", "active") != "active" or options.get("send", True) is not True:
                    raise ValueError("Only user messages sent to the active conversation are supported")
                blocks = params.get("content")
                if not isinstance(blocks, list) or not blocks or not all(
                    isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str) for b in blocks
                ):
                    raise ValueError("Host supports text content blocks only")
                content = "\n".join(b["text"] for b in blocks)
                if not content.strip():
                    raise ValueError("Panel message is empty")
                run.enqueue(content, "widget")
                result = {}
            else:
                run.record("bridge.unsupported", receipt)
                return web.json_response({"error": {"code": -32601, "message": "Unsupported host method: " + method}})
            run.record("bridge.ack", receipt)
            return web.json_response({"result": result})
        except Exception as exc:
            error = run.scrub(str(exc))
            run.record("bridge.error", {**receipt, "message": error})
            return web.json_response({"error": {"code": -32000, "message": error}})

    async def notified(request):
        run = get(request)
        body = await request.json()
        revision = body.get("revision")
        if not any(p["revision"] == revision for p in run.panels):
            raise ValueError("Unknown widget publication")
        run.record("widget.notified", {"revision": revision, "source": "browser",
                                      "methods": ["ui/notifications/tool-input", "ui/notifications/tool-result"]})
        return web.json_response({})

    async def panel_error(request):
        run = get(request)
        data = await request.json()
        run.record("widget.error", {"uri": data.get("uri"), "message": data.get("message"), "source": "browser"})
        return web.json_response({})

    async def delete(request):
        run = get(request)
        runs.pop(run.id)
        await run.close()
        return web.Response(status=204)

    async def cleanup(app):
        await asyncio.gather(*(run.close() for run in runs.values()))

    app.on_startup.append(load_models)
    app.on_cleanup.append(cleanup)
    app.add_routes([web.post("/runs", create), web.get("/runs/{id}", page), web.delete("/runs/{id}", delete),
                    web.get("/runs/{id}/events", events), web.get("/runs/{id}/state", state),
                    web.post("/runs/{id}/messages", message), web.get("/runs/{id}/widget", widget),
                    web.post("/runs/{id}/bridge", bridge), web.post("/runs/{id}/panel-error", panel_error),
                    web.post("/runs/{id}/notified", notified), web.get("/static/{file}", static)])
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scenario", type=Path)
    mode.add_argument("--handoff-only", action="store_true", help="Scenario 'handoff': observe composer input without a target or model")
    parser.add_argument("--port", default=8876, type=int)
    parser.add_argument("--stylesheet", type=Path, help="Override mock.css for design preview")
    args = parser.parse_args()
    web.run_app(make_app(args), host="127.0.0.1", port=args.port, print=lambda text: print(text, flush=True))


if __name__ == "__main__":
    main()
