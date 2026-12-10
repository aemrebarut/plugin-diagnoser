# OpenAI dice roller

This side-by-side demo tests a user-visible claim against the tool receipt that produced it. OpenAI’s **Call Server Tool** widget lets a customer choose d6, d12 or d20 and press **Roll**. The original displays the number and die type returned by the server. The deliberately broken version displays the right number with a hard-coded d20 label.

| Scenario | Interactive host | Upstream MCP endpoint | Captured result |
| --- | --- | --- | --- |
| `openai-dice` | [Healthy run](http://127.0.0.1:9460/runs/022f431a560b8471b5bea90b807f9bc2) | `http://127.0.0.1:9462/mcp` | [6 on a d6](evidence/openai-dice-desktop.png) |
| `openai-dice-broken` | [Broken run](http://127.0.0.1:9461/runs/dbffa2fcf1ee17d084e6e05330154fe4) | `http://127.0.0.1:9463/mcp` | [5 on a d20 after a d6 roll](evidence/openai-dice-broken-desktop.png) |

These links are local to the demo machine and identify the recorded runs while the hosts are running. Open each link, leave **d6** selected, and press **Roll** once. The last roll belongs to the mounted widget, so reopening a page gives you a fresh panel. The random number can differ on every press.

## What the tester checks

Use the same request on both routes:

> Open the Call Server Tool dice roller so I can roll a six-sided die myself.

1. The responding assistant calls `call_server_tool({})`. The host loads the real registered resource, `ui://call-server-tool/call-server-tool.html`, in the sandbox.
2. The customer presses **Roll** with the initial d6 selection. The widget calls the app-only `call_server_tool__roll_dice({"sides":6})`. Its JSON receipt contains `sides` and the random `rolled` number.
3. The tester checks the rendered suffix, `#call-server-tool-root span.text-blue-500`, for the exact text **on a d6**. The suffix is absent before the first roll. In the broken case the selected control still says **d6**, the server confirms six sides, and the panel says **on a d20**. Restoring the label binding to `result.sides` fixes it.

The host scenario files describe tool discovery and the MCP connection. The tester plan files describe the creator’s request, button and visible outcome. The two plans differ only in the scenario name.

| Scenario | Host configuration | Tester plan |
| --- | --- | --- |
| Healthy | [openai-dice.scenario.json](openai-dice.scenario.json) | [openai-dice.plan.json](openai-dice.plan.json) |
| Broken | [openai-dice-broken.scenario.json](openai-dice-broken.scenario.json) | [openai-dice-broken.plan.json](openai-dice-broken.plan.json) |

## Source and isolation

The source is OpenAI’s `openai/openai-apps-sdk-examples`, pinned to `18cc38e78a968712c357bacdc3c79fead5bfc6b4`. Its repository license is MIT, copyright 2025 OpenAI. The launcher uses the original React widget and the original MCP App Basics Node server. [Pinned widget](https://github.com/openai/openai-apps-sdk-examples/blob/18cc38e78a968712c357bacdc3c79fead5bfc6b4/src/call-server-tool/App.tsx) · [Pinned server](https://github.com/openai/openai-apps-sdk-examples/blob/18cc38e78a968712c357bacdc3c79fead5bfc6b4/mcp_app_basics_node/src/server.ts) · [Upstream license](https://github.com/openai/openai-apps-sdk-examples/blob/18cc38e78a968712c357bacdc3c79fead5bfc6b4/LICENSE) · [Local license copy](LICENSE.upstream)

The source is fetched once and installed with its frozen lockfile. A detached copy shares the dependency installation and receives a one-line JSX change. Both Node processes use byte-identical upstream server source. The upstream server operates statelessly and serves its own generated resources. Each host creates its own disposable conversation, and verification uses two fresh browser contexts. [Exact UI patch](wrong-die-label.patch)

Two packaging choices apply equally to both builds. The preparation script inlines the upstream-built JS and CSS into the generated widget HTML, because the upstream resource does not declare a static asset origin. The launcher binds the upstream HTTP listener to IPv4 loopback. Neither change alters the React control or the dice tool. The sandbox’s content policy stays in effect.

## Reproduce

From the Plugin Diagnoser repository root, use Git, Node.js, pnpm, Python 3.13 and an authenticated Codex CLI available to the host process. This run used Node 26.7.0, pnpm 9.15.0 and Codex 0.175.0. Desktop Chrome is required for the verification command.

```sh
uv venv --python 3.13
uv pip install -r host/requirements.txt -r onboarding/requirements.txt playwright==1.65.3
codex login status
demo_dir="$(mktemp -d)"
.venv/bin/python examples/openai-dice/prepare.py "$demo_dir"
.venv/bin/python examples/openai-dice/serve.py "$demo_dir"
```

Leave the last command running. From a second terminal, create fresh disposable runs and capture both outcomes:

```sh
evidence_dir="$(mktemp -d)"
.venv/bin/python examples/openai-dice/verify.py "$evidence_dir"
```

The verifier sends the same request through each new run’s message endpoint, opens desktop Chrome, and presses the widget button. It checks the assistant’s opener, the widget’s tool call, the server’s number and the actual result label. It writes screenshots and a JSON proof with the new URLs. Ctrl-C in the launcher stops the four demo processes. The temporary build and evidence directories remain available for inspection.

## Verification scope

Desktop Chrome observed an absent result label before the click and a newly rendered result afterward in each run. The healthy run matched the d6 receipt. The broken run preserved the server number and failed the die-label check. The host also logged the SDK’s unsupported size-change notification; both controls and results remained visible. This proof covers the loopback host and Playwright driver. Native ChatGPT and GPT Computer Use were not exercised. [Tool receipts and browser results](evidence/proof.json) · [Healthy panel](evidence/openai-dice-panel.png) · [Broken panel](evidence/openai-dice-broken-panel.png)

The independent tester also created both variants through its outer stdio MCP interface. In those runs the widget requested six sides at event 23 and received a successful six-sided receipt at event 24. The healthy run passed; the broken run failed the visible label check. These local watch pages show the tester’s browser without mounting another widget. [Watch the healthy run](http://127.0.0.1:19462/watch/23a92a1eeae22f005eadca9ca0aa5d25) · [Watch the broken run](http://127.0.0.1:19462/watch/f52f5409363abb882f247ae63a1e6d7d)
