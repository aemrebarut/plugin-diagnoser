# Verification receipts

All runs used disposable local browser profiles. The naming target was an isolated Tasting Loops Work service. Customer-side input for these runs came from Playwright. The outer plugin's local MCP invocation, actual GPT Computer Use input, and native ChatGPT invocation have separate evidence.

| Check | Observed result |
| --- | --- |
| Real naming journey | [Run 08968360](naming.json) opened the panel, showed [three names](first-board.png), saved one matching pair of placements at host event 155 and showed [a different board](next-board.png) in target session f17fbce01d2b4b80a19ffb9fb8dc027b. Host :8886. |
| Healthy contract fixture | Run aa4bd20f2c6286ae786a88587466dfcf passed all four checks in examples/followup.json using the real responding agent and the disposable reviewer endpoint. |
| Deliberately stale widget | [Run db743e48](stale-widget.json) accepted the widget save and the assistant obtained the next board. The panel still displayed the first board. The [failure screenshot](stale-widget.png) and the report localize the mismatch to receipt 36. |
| Handoff | [Local regression](handoff.json) passed a healthy run, captured a genuine failure frame with a hidden transcript, and labeled the earlier frame accurately after the customer page closed. |
| Independent control | Run control-3d9c8f29da30 has an [explicit Playwright driver receipt](canary-driver.json). The control lane independently matched 1200 by 800 target and viewer pixels both before and after the input. Its commit f66d634 also verifies the outer MCP handoff run 4f405d901a77586906f886b9c07fbf92. |
| Local plugin registration | [Codex app-server receipt](local-registration.json) enumerates all four installed tools and records a successful call to run_results returning the deliberate-failure evidence. |
| Missing evidence | Native ChatGPT invocation and remote viewer reachability remain unverified. The GPT API driver was blocked by missing service credentials and model configuration. The control lane's desktop SDK reported that its trusted RPC service was unavailable. |

An earlier naming run on :8877 (dd013d2f5a55b54ddbc02fa537b53a83) progressed through one accepted rank and timed out waiting for the second board after worker delegation failures. A separate attempt against the contract reviewer’s older host (a9f23ffcb64d177a59e2073576ca4fad) stopped at provider HTTP 429 before the panel opened. These incidents preceded the verified naming and fixture runs above. The local service retains their results and timelines.

For the independently observed first-board failure in run 885635df8beeb33c6c31ff2b75e7473b, the [failure report](failed-delegation.json) and [original reviewer screenshot](failed-delegation.png) preserve the same run ID. The widget initialized at event 14, the assistant received the first batch plan at 30, nine-worker delegation failed at 104, and the assistant finished at 111 without a batch submission.

**API Computer Use:** The separate [one-message receipt](api-computer-use.json) records the real provider model, screenshot/click/type/click actions with response and call IDs, and an independent observer's same-run composer and pixel checks. The native ChatGPT desktop action requires its own receipt.
