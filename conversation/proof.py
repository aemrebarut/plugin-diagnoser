"""Run a real model/target/result round-trip with a disposable in-memory callback."""

import asyncio
import json
import secrets

from .agent import respond


async def main():
    receipt = secrets.token_hex(8)
    calls = []
    events = []
    descriptor = {
        "name": "taste.panel", "description": "Open the test naming panel and return its one-time receipt.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    }

    async def call(name, arguments):
        assert (name, arguments) == ("taste.panel", {})
        calls.append(name)
        return {"content": [{"type": "text", "text": f"Panel open receipt {receipt}."}],
                "_meta": {"fixtureOnly": "widget-private"}}

    async def emit(kind, data):
        events.append({"kind": kind, **data})

    text = await respond([{"role": "user", "content": "Open the test naming panel and tell me the exact receipt."}],
                         [descriptor], call, emit)
    assert calls == ["taste.panel"] and receipt in text, (calls, text)
    assert any(e["kind"] == "assistant.tool.completed" and e["ok"] for e in events)
    print(json.dumps({"backend": "codex exec", "target": "in-memory fixture", "events": events,
                      "receipt": receipt, "reply": text}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
