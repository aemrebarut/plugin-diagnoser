# Plugin Diagnoser: architecture for the first real investigation

A creator has a plugin and a customer complaint: “I asked for names. The panel opened, but nothing appeared.” They give Diagnoser their development MCP endpoint, credentials if needed, and that complaint. Diagnoser opens their **existing registered widget** in a browser that ChatGPT Computer Use can operate. A creator can follow the run, inspect the evidence, fix their own plugin, and retry the same journey. Tasting Loops is the first customer. The date picker in the original brief is an internal test for the reporter.

## What the creator experiences

1. **Connect.** Discover the target’s opening tools and registered UI. Choose the opener if ambiguous. A compatible plugin should require no source change. If the widget depends on a host capability we lack, name it and explain its role.
2. **Describe a customer task.** For Tasting Loops: “Help me name my plugin. Show me three names, let me rank them, then show me another three.” The customer agent sees ordinary chat and panel controls. It should not need selectors, tool names, expected arguments, or the answer.
3. **Observe.** Open one run URL. The customer can type in the composer and operate the panel. The report connects the user-visible action to widget messages, target tool calls, receipts and subsequent UI. The creator can use the same URL to inspect the evidence and start a fresh run after a fix.
4. **Decide what failed.** If the host received a request for names but no assistant picked it up, show both facts, the elapsed time, and the last screenshot. If this run has no assistant attached, report that capability limit. A timeout alone cannot locate a bug in someone’s plugin.

## What runs where

| Component | Responsibility | Contract across lanes |
|---|---|---|
| Creator onboarding | Connect to a developer-supplied endpoint, discover openers, gather arguments and goal. Keep credentials server-side. | An editable scenario containing a connection reference, opener, customer prompt and expected outcome. |
| Browser host | Invoke the real opener, fetch its registered resource, mount it in a sandbox, and relay supported widget messages. Show a usable conversation beside the panel. | A run ID, one browser URL and ordered observations from that run. |
| Customer driver | ChatGPT Computer Use acts as the customer in the external browser. A human can use the same controls; Playwright can replay a known sequence. | The URL and customer goal go in. Driver identity, actions and screenshots come out. |
| Assistant inside the test conversation | Answer customer turns and handle widget-to-chat handoffs when that capability is provided. This is a different role from the agent playing the customer. | Identify the actor as model-backed, scripted or absent in every run. Scripted replies can exercise downstream UI but cannot validate model tool selection. |
| Diagnosis and ChatGPT entry point | Expose one tool, `run_test`. Compare expected observations to the recorded journey. For interactive runs return the run link promptly; attach the verdict when the run completes. | A report with the observed boundary, expected and actual outcome, evidence, and any unresolved host dependency. |

**Build shape:** One local package and one shared browser host. The target plugin stays a separate service with its own state. Use module boundaries and a per-run trace to support parallel work without introducing a network hop between each module. The Diagnoser tool can create a run and hand back its URL; driving Chrome requires a Computer Use-capable session with access to that browser.

## Parallel ownership

| Herdr lane | Owns | Can build independently against |
|---|---|---|
| Creator onboarding | Endpoint discovery, connection configuration, scenario format and actionable setup errors. | A small MCP endpoint; then discover Tasting Loops using the same command. |
| Customer session | Browser session, composer, assistant boundary, isolated Tasting Loops endpoint, and the shared Tasting Loops scenario. | The scenario contract and sample opener result. Owns the only interactive host URL. |
| Prototype / diagnosis | Widget resolution and bridge primitives consumed by the host, replay driver, evidence comparison and the ChatGPT-callable tool. | Sample events for reporting and a tiny widget for replay. Point the finished runner at the customer-session URL. |
| Coordinator | Integrate the three contracts and run a clean acceptance test against Tasting Loops. | One run ID per attempt; preserve links between customer actions, tool receipts and the visible board. |

## Demo acceptance

Start with an isolated Work-mode Tasting Loops endpoint and its production widget. Record whether the opener returned, the widget initialized, a request reached the conversation, a parent claimed the work, candidates were submitted, and cards appeared. If a board appears, rank it and check whether a distinct board becomes visible. A working run is a valid finding. A missing capability, a reproduced failure and a successful journey must yield distinguishable verdicts.

Use a separately labeled scripted-parent run only to test later ranking and refill steps when the original parent is unavailable. Record an actual Computer Use run separately from Playwright. The mock host cannot establish what native ChatGPT rendered or which actions its conversation scheduler took. Native receipts and a creator’s live observation can corroborate that final boundary.
