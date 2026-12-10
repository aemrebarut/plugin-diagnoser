# Plugin Journey Tester

Use Plugin Diagnoser in ChatGPT to check what customers see in your plugin.

> In my Tasting Loops plugin, after I save my preferences, do three new names appear? Use Plugin Diagnoser to check.

Watch the browser in the conversation and inspect the first failed step, its screenshot, and a suggested fix. For a new plugin or interaction, your local coding agent can use the repository or a test server URL to connect it and add the check.

- [Install in ChatGPT](https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/private-install.md)
- [Agent setup and illustrated test guide](https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/agent-setup.md)
- [Example with a passing and a failing run](https://github.com/aemrebarut/plugin-diagnoser/tree/main/examples/openai-dice)

This package contains the tester MCP server, live viewer, and skills for creator onboarding and Computer Use. The browser runner and responding assistant run on the machine configured in the setup guide.
