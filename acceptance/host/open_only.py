"""Test-only host variant for the real panel's manual continuation."""
from conversation import agent
from host.__main__ import main


class OpenOnlyFirstTurn(agent.Session):
    async def __call__(self, history, tools, call_tool, emit):
        if len(history) > 1:
            return await super().__call__(history, tools, call_tool, emit)

        # Keep the real thread's catalog stable. Limit first-turn execution
        # at the test callback so the real panel can trigger the follow-up.
        async def only_open(name, arguments):
            if name == "taste.panel":
                return await call_tool(name, arguments)
            return {"isError": True, "content": [{"type": "text", "text":
                    "This test leaves the opening batch for the panel. Wait for its next message."}]}

        await emit("acceptance.open_only", {"allowedTool": "taste.panel"})
        return await super().__call__(history, tools, only_open, emit)


if __name__ == "__main__":
    agent.Session = OpenOnlyFirstTurn
    main()
