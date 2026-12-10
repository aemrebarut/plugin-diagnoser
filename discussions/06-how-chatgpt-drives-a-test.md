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

**What has run?** A local Codex app-server discovered the four outer tools and called the installed tester. In the Tasting Loops browser test, Playwright entered the chat, waited for three real names, ranked them, saved, and verified a different board in the same target session. Native invocation from the ChatGPT app and GPT Computer Use acting in that browser are separate outstanding checks. The host now creates one parent Codex thread per run and sends composer and panel turns to it. Independent verification is tracked in the live build document. [Live progress](05-live-progress.md)

## How a request becomes browser actions

For example, the outer ChatGPT can make these calls in order (the ID below is a placeholder):

```text
create_run(request="Open the naming panel, rank two names, save once, and check that three different names appear.", scenario="tasting-loops")
drive_run(run_id="<returned runId>", driver="playwright")
run_results(run_id="<same runId>")
```

The creator supplies a goal in plain language. There is currently no per-run parameter for a list of clicks, model choice, selectors, or custom expected results. The tester service sets the timeout and model configuration. The scenario supplies the checks that decide whether the test passed.

| Driver | Where its actions come from | Current evidence |
|---|---|---|
| Playwright | A built-in scenario or preloaded creator plan. The naming script sends the request through the composer, waits for three names, places two at +1 and −1, saves once, and checks for a different board. Changing the wording of the request alone does not change those placements or add a new assertion. | A real Tasting Loops run passed. |
| GPT Computer Use | A separate API model receives the journey instruction, requests actions such as clicking, typing, dragging, scrolling or taking a screenshot, and receives a browser screenshot after each action batch. It chooses the next batch from the updated screen. | Implemented. An actual GPT-driven pass has yet to be verified. |

For a custom scripted scenario, the creator can preload a JSON plan with ordered checks. A check names the required MCP tool and caller, and can match the displayed text to a field in the result. A click specifies a widget selector and which check must pass first. The outer ChatGPT currently cannot supply or edit this plan through its four tools. [Example plan](../tester/examples/followup.json) · [Driver implementation](../tester/driver.py)
