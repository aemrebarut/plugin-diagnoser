"""Test-only host variant for exercising the real Tasting Loops panel's manual continuation."""
from conversation import agent
from host.__main__ import main

respond = agent.respond


async def open_then_continue(history, tools, call_tool, emit):
    # Work normally prefetches in its opening turn. Expose only the real opener for
    # that turn so the actual widget can request the pending batch via ui/message.
    if len(history) == 1:
        tools = [tool for tool in tools if tool["name"] == "taste.panel"]
        await emit("acceptance.open_only", {"modelTools": [tool["name"] for tool in tools]})
    return await respond(history, tools, call_tool, emit)


if __name__ == "__main__":
    agent.respond = open_then_continue
    main()
