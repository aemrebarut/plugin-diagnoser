# Plugin Diagnoser

Use Plugin Diagnoser in ChatGPT to check what customers see in your plugin.

> In my Tasting Loops plugin, after I save my preferences, do three new names appear? Use Plugin Diagnoser to check.

Desktop Computer Use in ChatGPT Work and Codex can’t operate ChatGPT itself. Plugin Diagnoser gives the agent a **browser-based mock of ChatGPT** where a real assistant responds and your plugin’s actual panel opens inline or on the side. [OpenAI’s Computer Use guidance](https://learn.chatgpt.com/docs/computer-use#safety-guidance)

ChatGPT can play the customer: ask a question, click a control, change its mind in a follow-up, and check what appeared on screen. [Supported interactions](https://github.com/aemrebarut/plugin-diagnoser/blob/main/host/README.md)

Watch the browser in the conversation and inspect the first failed step, its screenshot, and a suggested fix. For a new interaction on a connected plugin, describe the actions and the result you expect. Your agent registers that check in chat. For a new plugin, share its repository or a test server URL. Your agent can connect it.

- [Install in ChatGPT](https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/private-install.md)
- [Agent setup and illustrated test guide](https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/agent-setup.md)
- [Example with a passing and a failing run](https://github.com/aemrebarut/plugin-diagnoser/tree/main/examples/openai-dice)

This package contains the tester MCP server, live viewer, and skills for creator onboarding and Computer Use. The browser runner and responding assistant run on the machine configured in the setup guide.
