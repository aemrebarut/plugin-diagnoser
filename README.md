# Plugin Diagnoser

Tell ChatGPT what seems broken in your plugin. Plugin Diagnoser runs the interaction in a browser and shows you what a customer actually sees.

> In my Tasting Loops plugin, clicking **Save preferences** should show three new names. Can you use Plugin Diagnoser to check?

Watch the test in your conversation. If a step fails, you get the screenshot, what was expected, what appeared instead, and a suggested fix. After a fix, ask ChatGPT to run the same test again.

![A test report showing that the customer rolled a six-sided die but the widget displayed d20](onboarding/images/dice-diagnosis-evidence.png)

**First time testing your plugin?** If the plugin or interaction hasn’t been set up, share its repository or a test server URL. A local coding agent can connect it and add the check. Once it’s ready, ask for the test in plain language.

<a id="the-long-version"></a>

## Guides

- [Install the tester in ChatGPT](docs/private-install.md)
- [For coding agents: connect a plugin, run a test, and diagnose a failure](docs/agent-setup.md)
- [See a real passing and failing test](examples/openai-dice/README.md)
- [Download the plugin package](https://github.com/aemrebarut/plugin-diagnoser/releases/latest)
