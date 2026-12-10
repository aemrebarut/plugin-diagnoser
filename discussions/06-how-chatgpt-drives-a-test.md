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

**What has run?** A local Codex app-server discovered the four outer tools and called the installed tester. In the Tasting Loops browser test, Playwright entered the chat, waited for three real names, ranked them, saved, and verified a different board in the same target session. A subsequent run from this conversation called the outer tester. The API Computer Use driver independently passed the one-message check. Built-in ChatGPT desktop control is tracked separately. The host now creates one parent Codex thread per run and sends composer and panel turns to it. Independent verification is tracked in the live build document. [Live progress](05-live-progress.md)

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
| GPT Computer Use | A separate API model receives the journey instruction, requests actions such as clicking, typing, dragging, scrolling or taking a screenshot, and receives a browser screenshot after each action batch. It chooses the next batch from the updated screen. | Verified for a unique phrase on the mock with gpt-6.2-sol. The full Tasting Loops journey was verified with Playwright. |

For a custom scripted scenario, the creator can preload a JSON plan with ordered checks. A check names the required MCP tool and caller, and can match the displayed text to a field in the result. A click specifies a widget selector and which check must pass first. The outer ChatGPT currently cannot supply or edit this plan through its four tools. [Example plan](../tester/examples/followup.json) · [Driver implementation](../tester/driver.py)

## How we verify genuine Computer Use

We have verified Playwright-operated runs and a read-only viewer of the same browser. The API driver now has a [verified model-action receipt](../tester/evidence/api-computer-use.json). Built-in desktop control uses a separate witness.

1. **Start with one harmless action.** Create a fresh run with scenario `handoff`. The tester generates a one-time phrase. Attach the independent observer to the assigned browser tab before input and record the blank baseline. Keep the read-only watch page open separately.
2. **Use the actual intended driver.** For the API-backed route, configure the tester process with `OPENAI_API_KEY` and a computer-capable `PD_COMPUTER_MODEL`, then call `drive_run(run_id, "gpt-computer-use")`. The model chooses the actions and the service translates them into browser input. Do not fall back to the Playwright journey during this check. For a claim about ChatGPT’s own Computer Use, repeat from a ChatGPT client with that capability enabled, driving the external mock browser. The headless API test by itself cannot establish native-client control. [OpenAI’s Computer Use guide](https://developers.openai.com/api/docs/guides/tools-computer-use)
3. **Require three matching receipts.** Capture a real driver action (API response/call ID on the API route), the exact phrase as a composer-originated event under the assigned run ID, and matching changed target/viewer screenshots from the observer. A model saying “done,” a screenshot of the wrong tab, or a scripted driver typing the phrase cannot satisfy this gate.
4. **Run the real journey.** Have the same verified driver ask Tasting Loops for names, place two, save once, and observe a different board. Where the claim includes invocation from ChatGPT, begin by calling the installed tester plugin in native ChatGPT and retain that tool receipt alongside the same run ID.

The built-in local observer, the previous Playwright evidence, and the intentionally frozen-view test are in the [control reviewer’s receipt](../acceptance/control/README.md). A paid API run uses the tester service’s API credentials. It is independent of the Codex login used by the assistant inside the mock.
