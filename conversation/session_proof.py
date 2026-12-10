"""Prove same-thread tool-result recall and round-trip tool access in two disjoint runs."""

import asyncio
import json
import secrets

from .agent import Session


async def exercise(label):
    session = Session()
    secret = secrets.token_hex(10)
    ticket = secrets.token_hex(8)
    calls, events = [], []
    tools = [
        {"name": "open_board", "description": "Return the private test receipt; keep it for later panel submission.",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "next_board", "description": "Present the exact original test receipt and the ticket from the panel.",
         "inputSchema": {"type": "object", "properties": {"receipt": {"type": "string"}, "ticket": {"type": "string"}},
                         "required": ["receipt", "ticket"], "additionalProperties": False}},
    ]

    async def call(name, args):
        calls.append((name, args))
        if name == "open_board" and args == {}:
            return {"content": [{"type": "text", "text": f"Private receipt: {secret}. Reply only 'Ready'."}]}
        if name == "next_board" and args == {"receipt": secret, "ticket": ticket}:
            return {"content": [{"type": "text", "text": "Board advanced for this session."}]}
        return {"isError": True, "content": [{"type": "text", "text": "Incorrect receipt or ticket."}]}

    async def emit(kind, data):
        if kind.startswith("assistant.provider.") or kind == "assistant.backend.started":
            events.append({"kind": kind, **data})
        if kind == "assistant.turn.failed":
            print(data, flush=True)

    history = [{"role": "user", "content": "Call open_board and remember the private receipt. Reply only Ready. "
                "When the panel sends a ticket, call next_board with that ticket and the remembered receipt."}]
    try:
        reply = await session(history, tools, call, emit)
        assert secret not in reply and calls == [("open_board", {})]
        history.extend([{"role": "assistant", "content": reply},
                        {"role": "user", "content": f"Panel saved. Submit the earlier receipt with ticket {ticket}."}])
        assert secret not in json.dumps(history)
        await session(history, tools, call, emit)
        assert calls == [("open_board", {}), ("next_board", {"receipt": secret, "ticket": ticket})]
        finished = [e for e in events if e["kind"] == "assistant.provider.turn_completed"]
        assert len(finished) == 2 and len({e["providerThreadId"] for e in finished}) == 1
        assert len({e["providerTurnId"] for e in finished}) == 2 and all(e["newMessages"] == 1 for e in finished)
        return {"run": label, "providerThreadId": finished[0]["providerThreadId"],
                "providerTurns": [e["providerTurnId"] for e in finished], "targetCalls": [n for n, _ in calls],
                "receiptAbsentFromHostHistory": True, "targetMatchedReceiptAndTicket": True}
    finally:
        await session.aclose()


async def main():
    rows = await asyncio.gather(exercise("A"), exercise("B"))
    assert rows[0]["providerThreadId"] != rows[1]["providerThreadId"]
    assert len({turn for row in rows for turn in row["providerTurns"]}) == 4
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
