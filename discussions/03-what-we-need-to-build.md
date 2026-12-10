# What we need to build

A creator asks our tester plugin in ChatGPT to try a customer journey against their existing plugin. The tester drives a browser session containing a working chat and the creator’s actual panel. The creator can follow that run and gets evidence of what happened. Tasting Loops is our first customer.

## The four pieces you named

| Piece | Minimum working version |
| --- | --- |
| Browser host | A reachable page with a conversation, composer, and plugin panel. Load the HTML the creator’s MCP server actually advertises into a sandboxed iframe. Implement the host bridge for initialization, tool calls, results, and panel-to-chat messages. Report unsupported capabilities explicitly. |
| Tester plugin and browser driver | From ChatGPT, accept a plain-language test request, create a run, and give the driver and viewer access to the same session. GPT Computer Use operates the visible browser. Playwright captures events and checks outcomes. Start with a watch link. Embedding the watch view inside ChatGPT can follow. |
| Responding agent | A real assistant in the mock receives customer messages, discovers and calls the connected plugin’s tools, consumes results, and continues the conversation. A panel follow-up must enter that same conversation. Keep the model backend interchangeable. |
| Creator onboarding | A skill inspects the creator’s existing project, connects a test endpoint and credentials, discovers the panel entrypoint, and runs a first-open check. Tell the creator exactly which integration step failed. A compatible plugin should need no UI rewrite. |

## Three things that make this a tester

1. **One session all the way through.** Associate the test request, browser, mock conversation, and target plugin session with one run ID. Keep the two agent roles distinct. The driver acts as the customer. The assistant inside the mock decides how to respond and which tools to call. If the driver silently completes a missed tool call, it can make a broken plugin look healthy.
2. **A definition of success and a failure trace.** Turn the creator’s request into observable checks. Record the chat, bridge messages, tool requests and outcomes, and screenshots at key steps on one timeline. Return the first failed check with its evidence. Distinguish a host acknowledgment, an assistant tool call, and a visible panel update. Our first Tasting Loops bug crossed exactly those boundaries.
3. **An isolated place to test.** Give each run a fresh browser context and a disposable target session or creator-provided test account. Keep credentials on the server and redact them from reports. A browser reset alone cannot undo writes to the creator’s backend.

## First proof

**Prove the browser handoff first.** From our plugin in ChatGPT, request a run and have GPT Computer Use type a unique phrase into the hosted mock. Have Playwright observe that phrase and show it to the viewer under the same run ID. A URL that opens successfully proves reachability. This check also proves control of the intended session. The exact Computer Use connection and the embedded watch view still need verification.

Then connect Tasting Loops and ask: “Name this plugin, rank the first three names, save, and show me the next three.” Pass when the mock assistant uses the real tools, the first board renders, one preference submission is accepted, and a different board appears. If it stalls, return the last successful step, the next expected event, and a screenshot. This establishes behavior in our host. Native ChatGPT compatibility remains a separate verification.

## Parallel ownership

The browser host owns the widget bridge. The conversation lane owns message history and tool execution. The tester lane owns the outer ChatGPT plugin, run creation, browser control, and viewing. The onboarding lane owns creator setup and the Tasting Loops acceptance scenario. Agree on the run ID, ordered event format, and pass criteria up front. These can be modules in one service for the demo.
