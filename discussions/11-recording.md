# Plugin Diagnoser · recording run sheet

**Goal:** In ChatGPT, show a creator asking for a plugin test, watching the actual tester browser, and receiving evidence of what the customer saw. The opening example is OpenAI’s dice roller, with Tasting Loops available as a longer example. The responding assistant uses a real Codex session. For this rehearsal, Playwright operates the customer controls. Built-in desktop Computer Use and the API-backed driver have separate evidence.

| Pacific time | Gate |
| --- | --- |
| 2:45 PM | Freeze the composer and visual changes. |
| 3:00 PM | Freeze the build. Require a healthy tunnel, verified viewer frames and an end-to-end run. |
| 3:00–3:15 PM | Rehearse in the same ChatGPT workspace and browser that will be recorded. |
| 3:30 PM | Start recording. |

## Recommended opening for the recording

Use OpenAI’s MIT-licensed **Call Server Tool** dice roller first. It gives the audience a one-click expectation: a six-sided die should be labeled d6. Run the same customer journey against the unmodified app and a copy with one deliberate label change. The broken copy still requests a six-sided roll, but the widget displays d20. The report pinpoints the label and includes the screenshot and a suggested fix. The customer driver is Playwright. A real Codex model opens the plugin in the mock. [Upstream and patch](../examples/openai-dice/README.md) · [Paired evidence](../tester/evidence/openai-dice-pair.json)

1. In ChatGPT, ask: **“Use Plugin Diagnoser to test scenario `openai-dice` with Playwright. Set the run request to “Open the dice roller so I can roll a six-sided die.” Press Roll and check that the visible result says d6. Show the runner using open_viewer.”**
The Playwright driver sends the run request as the customer’s first chat message. Put the customer’s words there. The selected plan checks the visible d6 label. A numeric result such as 4 can be in range even when that label is wrong.

2. Follow up: **“Run that same test on `openai-dice-broken`. Show me the first failed check, its screenshot, and a potential fix.”**
3. If the native conversation still shows a gray placeholder, switch to the same-run watch page in Chrome for the visual portion. Explain that the plugin returned the evidence and Chrome is displaying the runner. Keep Tasting Loops as the longer example if time allows.

## In ChatGPT

1. After the coordinator confirms the viewer rollout, refresh the Plugin Diagnoser connection and start a new conversation with the tester selected.
2. Say **“Use Plugin Diagnoser to test Tasting Loops. Show me the live browser. Use Playwright to ask for three names, place the two candidates, save once, and verify that a different board appears. Tell me what passed.”** Keep this run ID throughout. The viewer follows the browser that performs the test.
3. Show the live board and its transition. For the verdict, look for one saved rank, a different board in the same target session and the driver label. If generation takes time, explain what the on-screen tool activity shows.
4. Say **“Show the recorded failure for run db743e48066bbd433a9be9faf66f939b. What was the first failed check? Show its screenshot and suggest a fix.”** This is a deliberately stale test widget. The assistant obtained the next board, but the visible widget kept the old one. The report distinguishes those two events.

**Fallback:** If the native panel does not paint, open the same run’s read-only watch link in Chrome. Call it the external viewer. If a live run stalls during recording, explicitly switch to the recorded successful run. [Successful rehearsal](http://127.0.0.1:18878/watch/971b69906652958752780705f393d862) · [Stale-widget failure](http://127.0.0.1:18878/watch/db743e48066bbd433a9be9faf66f939b)

**What this proves:** The mock hosts the creator’s registered widget, and the named driver checked what happened in that browser. A regular Chrome tab opened separately can share the same server-side run while having different pixels and local widget state. The demo viewer is read-only and follows the tester-assigned tab.
