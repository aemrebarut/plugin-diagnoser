# Plugin Diagnoser

Plugin Diagnoser lets a plugin creator ask ChatGPT to try a customer journey against their existing plugin. The test runs in a browser with a working chat, a responding assistant, and the plugin’s own panel. The tester operates the interface as a customer and records what happened.

The first journey uses Tasting Loops. Ask for names, rank the first three, save, and check that a different board appears. A useful failure report shows the last successful step and its evidence, down to whether the panel sent a message, the assistant called a tool, and the next board rendered.

The build is in progress. The separate capabilities under verification include GPT Computer Use, Playwright observation, native invocation of the tester plugin, and same-session viewing. [Current product brief](discussions/03-what-we-need-to-build.md) · [Build lanes and acceptance criteria](discussions/04-build-lanes.md)

## Project origin

This project began as a separate effort during the December 10, 2026 Built for ChatGPT hackathon. Debugging the Tasting Loops ranking widget exposed a need to distinguish UI problems, messages rejected by a host, and backend errors. A two-page hackathon brief laid out the host, runner, and diagnostic report before implementation began. This repository’s initial commit records that plan. The first prototype is in development.

The standalone host tests the widget and its MCP interactions. ChatGPT’s native rendering, tool selection and conversation scheduling require a check inside ChatGPT. [Tasting Loops](https://github.com/aemrebarut/tasting-loops) · [MCP Apps Basic Host](https://github.com/modelcontextprotocol/ext-apps/tree/main/examples/basic-host)
