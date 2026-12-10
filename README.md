# Plugin Diagnoser

Plugin Diagnoser is a developer tool for testing MCP Apps widgets from ChatGPT. The planned `run_test` tool accepts a test scenario, opens the target’s registered widget in a standalone browser host, and returns a verdict with a link to the run.

The first investigation uses Tasting Loops itself. A creator asks for three names, ranks them in the real panel, and expects another board. The tester follows the customer’s journey and records where the request reached the widget, conversation and server. A deliberately faulty date picker from the original brief is a small internal regression for the diagnostic report. [Engineering architecture and lane ownership](discussions/02-engineering-architecture.md)

## Project origin

This project began as a separate effort during the December 10, 2026 Built for ChatGPT hackathon. Debugging the Tasting Loops ranking widget exposed a need to distinguish UI problems, messages rejected by a host, and backend errors. A two-page hackathon brief laid out the host, runner, and diagnostic report before implementation began. This repository’s initial commit records that plan. The first prototype is in development.

The standalone host tests the widget and its MCP interactions. ChatGPT’s native rendering, tool selection and conversation scheduling require a check inside ChatGPT. [Tasting Loops](https://github.com/aemrebarut/tasting-loops) · [MCP Apps Basic Host](https://github.com/modelcontextprotocol/ext-apps/tree/main/examples/basic-host)
