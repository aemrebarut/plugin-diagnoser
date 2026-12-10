"""Run-local transcript, target connection, serialized assistant turns and evidence."""
import asyncio
from datetime import datetime, timezone
import os
import re
import secrets

_INHERIT_MODEL = object()


def visible(tool, audience):
    meta = tool.get("_meta") or {}
    return audience in meta.get("ui", {}).get("visibility", ["model", "app"])


def widget_uri(value):
    meta = value.get("_meta") or {}
    return meta.get("ui", {}).get("resourceUri") or meta.get("openai/outputTemplate") or meta.get("ui/resourceUri")


class Run:
    def __init__(self, scenario, request, target, respond, config, *, models=None):
        self.id = secrets.token_hex(16)
        self.scenario = scenario
        self.target = target
        self.respond = respond
        self.models = {"": "Host default", **(models or {})}
        self.selected_model = ""
        self.secret = os.environ.get(config.get("connection", {}).get("bearerEnv", ""), "")
        self.request = self.scrub(request)
        self.tools = {}
        self.events = []
        self.history = []
        self.queue = asyncio.Queue()
        self.task = None
        self.state = "ready"
        self.panels = []
        self.resources = {}
        self.record("run.created", {"scenario": scenario, "request": request, "handoffOnly": respond is None})

    def scrub(self, value):
        if isinstance(value, dict):
            return {key: ("[redacted]" if re.fullmatch(r"authorization|password|access[_-]?token|bearer|api[_-]?key|secret", key, re.I)
                          else self.scrub(item)) for key, item in value.items()}
        if isinstance(value, list):
            return [self.scrub(i) for i in value]
        if isinstance(value, str):
            if self.secret:
                value = value.replace(self.secret, "[redacted]")
            return re.sub(r"(?i)\bBearer\s+[^\s\"',}]+", "Bearer [redacted]", value)
        return value

    def record(self, kind, data):
        event = {"seq": len(self.events) + 1, "runId": self.id, "at": datetime.now(timezone.utc).isoformat(),
                 "kind": kind, "data": self.scrub(data)}
        self.events.append(event)
        return event

    async def emit(self, kind, data):
        self.record(kind, data)

    def enqueue(self, content, source, *, model=_INHERIT_MODEL):
        if model is _INHERIT_MODEL:
            model = self.selected_model
        if not isinstance(model, str) or model not in self.models:
            raise ValueError("Unknown model selection. Choose an ID from modelOptions.")
        self.selected_model = model
        event = self.record("chat.message", {"role": "user", "content": content, "source": source, "model": model})
        if self.respond is None:
            self.record("handoff.observed", {"source": source})
            return
        self.queue.put_nowait(event)
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.drain())

    async def drain(self):
        while not self.queue.empty():
            message = self.queue.get_nowait()
            turn = {"userMessageSeq": message["seq"]}
            self.history.append({"role": "user", "content": message["data"]["content"]})
            self.state = "responding"
            self.record("assistant.started", turn)
            try:
                model = message["data"]["model"]
                answer = await self.respond(list(self.history), [t for t in self.tools.values() if visible(t, "model")],
                                            self.assistant_call, self.emit, **({"model": model} if model else {}))
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError("Assistant returned empty text")
                self.record("chat.message", {**turn, "role": "assistant", "source": "assistant", "content": answer})
                self.history.append({"role": "assistant", "content": self.scrub(answer)})
                self.record("assistant.finished", turn)
                self.state = "ready"
            except Exception as exc:
                self.state = "failed"
                self.record("assistant.error", {**turn, "message": str(exc)})

    async def assistant_call(self, name, arguments):
        return await self.call(name, arguments, "assistant")

    async def call(self, name, arguments, caller):
        tool = self.tools.get(name)
        if not tool or not visible(tool, "app" if caller == "widget" else "model"):
            raise ValueError("Tool unavailable to " + caller)
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be an object")
        call = self.record("tool.call", {"caller": caller, "name": name, "arguments": arguments})
        receipt = {"caller": caller, "name": name, "callSeq": call["seq"]}
        try:
            result = self.scrub(await self.target.call(name, arguments))
            self.record("tool.result", {**receipt, "isError": bool(result.get("isError")), "result": result})
        except Exception as exc:
            self.record("tool.error", {**receipt, "message": str(exc)})
            raise
        uri = widget_uri(result) or widget_uri(tool)
        if caller == "assistant" and uri and not result.get("isError"):
            try:
                if not isinstance(uri, str) or not uri.startswith("ui://"):
                    raise ValueError("Expected a registered ui:// resource")
                if uri not in self.resources:
                    if hasattr(self.target, "read_widget"):
                        resource = await self.target.read_widget(uri)
                    else:
                        resource = {"html": await self.target.read(uri), "meta": {}}
                    html = resource["html"]
                    if not isinstance(html, str) or not html.strip():
                        raise ValueError("Resource returned empty HTML")
                    self.resources[uri] = {"html": html.replace(self.secret, "[redacted]") if self.secret else html,
                                           "meta": self.scrub(resource["meta"])}
                event = self.record("widget.published", {"uri": uri, **receipt})
                self.panels.append({"uri": uri, "revision": event["seq"], "name": name,
                                    "input": {"arguments": self.scrub(arguments)}, "result": result})
            except Exception as exc:
                self.record("widget.error", {"uri": uri, "message": str(exc), **receipt})
        return result

    async def close(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        try:
            if self.respond and hasattr(self.respond, "aclose"):
                await self.respond.aclose()
        finally:
            if self.target and hasattr(self.target, "aclose"):
                await self.target.aclose()
