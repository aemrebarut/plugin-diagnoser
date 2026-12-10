# Plugin Journey Tester

Use Plugin Diagnoser in ChatGPT to check what customers see in your plugin.

> In my Tasting Loops plugin, after I save my preferences, do three new names appear? Use Plugin Diagnoser to check.

Plugin Diagnoser opens a **browser-based mock of ChatGPT**. A real assistant responds in the conversation, and your plugin’s own interface appears inline or in a side panel. A testing agent can type a message, click a button in the panel, and inspect the screen to see whether the action worked.

Watch the browser in the conversation and inspect the first failed step, its screenshot, and a suggested fix. For a new plugin or interaction, share its repository or a test server URL. Your agent can connect it.

- [Install in ChatGPT](https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/private-install.md)
- [Agent setup and illustrated test guide](https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/agent-setup.md)
- [Example with a passing and a failing run](https://github.com/aemrebarut/plugin-diagnoser/tree/main/examples/openai-dice)

This package contains the tester MCP server, live viewer, and skills for creator onboarding and Computer Use. The browser runner and responding assistant run on the machine configured in the setup guide.
