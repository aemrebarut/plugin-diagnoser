# Plugin Diagnoser

Tell ChatGPT what seems broken in your plugin. Plugin Diagnoser runs the interaction in a browser and shows you what a customer actually sees.

> In my Tasting Loops plugin, clicking **Save preferences** should show three new names. Can you use Plugin Diagnoser to check?

Desktop Computer Use in ChatGPT Work and Codex can’t operate ChatGPT itself. Plugin Diagnoser gives the agent a **browser-based mock of ChatGPT** where a real assistant responds and your plugin’s actual panel opens inline or on the side. [OpenAI’s Computer Use guidance](https://learn.chatgpt.com/docs/computer-use#safety-guidance)

ChatGPT can play the customer: ask a question, click a control, change its mind in a follow-up, and check what appeared on screen. [Supported interactions](host/README.md)

Watch the test in your conversation. If a step fails, you get the screenshot, what was expected, what appeared instead, and a suggested fix. After a fix, ask ChatGPT to run the same test again.

![A request in your ChatGPT chat goes to Plugin Diagnoser, which drives the separate browser mock containing a real assistant and your plugin panel. The live view and diagnosis return to your chat.](docs/images/how-testing-works.svg)

**First time testing your plugin?** For a new plugin, share its repository or a test server URL. Your agent can connect it. Once connected, describe any new interaction in chat. The agent can register a supported browser check and run it there.

<a id="the-long-version"></a>

## Guides

- [Install the tester in ChatGPT](docs/private-install.md)
- [For coding agents: connect a plugin, run a test, and diagnose a failure](docs/agent-setup.md)
- [See a passing and failing draw.io test](examples/drawio/README.md)
- [Download the plugin-diagnoser-plugin package](https://github.com/aemrebarut/plugin-diagnoser/releases/latest)
