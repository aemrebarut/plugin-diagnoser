# How ChatGPT drives a Plugin Diagnoser test

A creator asks the outer ChatGPT conversation to test a customer journey. The Plugin Journey Tester package gives that conversation four MCP tools. The local tester service owns the browser tab for the lifetime of the run. The run ID connects the tools, browser, watch link, screenshots and results.

| Outer tool | What ChatGPT can do |
|---|---|
| `create_run(request, scenario)` | Choose a configured plugin scenario, pass the creator's instructions, and get an isolated browser, a run ID, the expected checks and a watch URL. The default scenario is Tasting Loops. |
| `drive_run(run_id, driver)` | Start a customer driver in that exact tab. The two choices are GPT Computer Use and Playwright. If Computer Use lacks required configuration, the call reports a blocker. Playwright is a separate explicit choice. |
| `run_results(run_id)` | Poll for progress and read the actual driver, passed checks, first failed check, screenshots, and timeline. The outer conversation can explain this evidence to the creator. |
| `close_run(run_id)` | Release the browser and host session. The tester retains the local evidence files. |

**Who clicks and types?** The outer conversation starts a driver. In GPT Computer Use mode, a separate Responses API model requests screenshots and actions such as click, type, scroll, drag and keypress. The service executes those actions in the assigned browser using Playwright and returns screenshots to the driver. That path needs an API credential and a computer-capable model on the tester service. In Playwright mode, the driver performs the steps in the configured journey. The current four outer tools support starting and observing a journey; they do not expose individual clicks or mid-run steering to the outer conversation.

**Who answers in the mock?** A separate, real Codex assistant reads the customer's chat and panel follow-ups. Its private MCP bridge exposes the creator plugin’s model-visible tools, such as `taste.panel` and `taste.batch`. Calls reach the disposable Tasting Loops server. The host mounts the actual registered panel and routes its interactions. The outer tester receives evidence and can explain an outcome without filling in names or scores itself.

**What has run?** A local Codex app-server discovered the four outer tools and called the installed tester. In the Tasting Loops browser test, Playwright entered the chat, waited for three real names, ranked them, saved, and verified a different board in the same target session. Native invocation from the ChatGPT app and GPT Computer Use acting in that browser are separate outstanding checks. Persistent parent Codex thread continuity across mock chat turns is tracked in the live build document. [Live progress](05-live-progress.md)
