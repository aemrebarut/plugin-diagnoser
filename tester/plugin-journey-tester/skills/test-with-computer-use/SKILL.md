---
name: test-with-computer-use
description: Run or troubleshoot a Plugin Journey Tester browser check with ChatGPT desktop Computer Use or the API driver. Use when locating the disposable Chrome window, distinguishing it from the watch page, or verifying who performed a test action.
---

# Test a plugin with Computer Use

Choose the driver the creator requested. For **ChatGPT desktop’s built-in Computer Use**, operate the external Chrome mock via the desktop computer tool. For the **API-backed computer driver**, use `drive_run(run_id, "gpt-computer-use")`. These produce separate evidence. Use scripted Playwright input only if the creator chooses that driver.

After creating a run for a requested test, immediately call `open_viewer(run_id)` in the original conversation before operating the browser. Keep that viewer and driver on the same ID. The pane shows the requested journey, verified checks, live observations and the final report. Use the actual observed driver when describing the result.

## When tab search only sees the user's regular Chrome

For a built-in Computer Use check on this machine, give the agent the **interactive run URL** from the operator's `observer.json` field `url`. Ask it to open that URL in its accessible Chrome profile, check the full run ID, type the assigned phrase into the mock composer and click Send once. Skip further tab searches. The host stores the conversation by run ID. This applies to host-backed runs; fixtures that store state in the tab require their original tab.

Keep the native action trace and compare the submitted phrase with the composer event in that run's host timeline. This establishes submission when the two agree. The tester's watch stream still captures its dedicated browser. It cannot certify pixels, focus or clicks in the user's regular Chrome tab; collect a screenshot from native Computer Use for those. For a test that specifically requires a same-tab Playwright witness, use the original headed tab with its attached observer.

## Find the native test window for a same-tab witness

1. Reuse the run the operator prepared. Otherwise call `create_run` once with the agreed journey and scenario. For the one-message check, a host configured for `handoff` returns a unique `nonce`. Keep the full `runId`, nonce, and watch link together. The operator starts the tester with `PD_HEADED=1` for a visible Chrome window. A headless run needs a fresh headed setup before desktop control can act.
2. The tester launches **a separate Google Chrome instance with a temporary profile**. The user's normal Chrome window and its tabs may look identical. Use desktop Computer Use to inspect Chrome's open **windows**, including the separate instance. Match the tab titled **Plugin Diagnoser · <first eight characters of runId>** where available. Older hosts use **Plugin Diagnoser · Run workspace**. Confirm that the address path is **`/runs/<full runId>`** and that the page shows the expected request. A watch page has **`/watch/<runId>`** and displays screenshots.
3. If window selection only shows the personal profile, ask the operator to bring the existing test window forward (macOS Mission Control or Chrome's Window menu can help). The operator can focus the original tab and leave its contents untouched. Click the composer only after checking the run ID. Opening the URL in another tab creates a different browser target for the witness. If the original tab closed, report that and provision a fresh run and witness.
4. For a witnessed phrase test, wait for the observer's **READY** signal before input. Ask ChatGPT desktop to use Computer Use on the identified Chrome window: “In the existing Plugin Diagnoser tab for run <id>, type <nonce> in the message box and click Send once.” The operator supplies this instruction in ChatGPT and leaves the typing in the mock to the model. For a full journey, follow the creator's visible steps in that same tab.
5. Retain the desktop Computer Use action trace and match it with the browser event, run ID, and independent viewer capture. Report who acted and what the browser showed. A matching phrase alone cannot identify the actor. In an externally driven native check `run_results` can remain `ready` because the service never started its own driver.

If desktop control cannot see Chrome, check ChatGPT desktop **Settings → Computer use**, the workspace’s access and Chrome approval. On macOS the system may prompt for Screen Recording and Accessibility. The operator handles those prompts. If the tool is unavailable in this conversation, give the exact window, run and prompt to a Computer Use-enabled desktop conversation. [ChatGPT desktop setup](https://learn.chatgpt.com/docs/computer-use)

## API-backed check

The tester service needs an authorized `OPENAI_API_KEY` and a computer-capable `PD_COMPUTER_MODEL` in its own environment. Keep credentials on the tester machine. Create the run, wait for the witness if requested, start `drive_run`, then poll `run_results`. Verify the attributed driver, input action receipt, visible outcome and screenshots. A blocked result with zero actors means no action occurred.
