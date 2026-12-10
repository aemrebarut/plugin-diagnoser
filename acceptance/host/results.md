# Recorded checks on December 10, 2026

All inputs came through Playwright on the local host. The Tasting Loops launcher used a disposable copy of upstream commit `2b915df` and a separate SQLite database. The fixture checks used a separate MCP server. Numbers prefixed with “target” refer to that server's own evidence, independent of the host timeline.

## Integrated host on f8ed506

**Real Tasting Loops passed without a retry.** Run `9caaad66a65e7a43589a66643771ef34` used the ordinary production host on loopback, with no fault injection or restricted opener. The customer asked the assistant to wait for the panel's Continue button. The published HTML digest matched the target, and the real widget initialized at host event 18. Its follow-up at 40 entered the original chat at 41. The assistant claimed the exact session and batch from both text blocks at 51. Provider thread `01a261ec-e78f-70f1-887b-4dec5b0c1c4e` ran the opening turn `01a261ec-e7e8-7063-b1ff-f6e757407849` and the panel turn `01a261ed-016a-72f3-a9c1-99832ef06772`.

| Check | Host and target evidence |
| --- | --- |
| First board | Host call 147 and target acceptance 2528 yielded **DuetCog, Duet Trim Dial, TrimVise**. |
| Save | One widget rank (host 157, target 2531) changed the human count from 0 to 1. |
| Second board | The same panel turn requested the refill without another customer action. Host call 349 and target acceptance 2622 yielded **Trim the Duet Dial, DuetCog, TrimVise** in a new round in target session `d5ba4f0ff3354485bfdbdc1a8184afa5`. Both names and scores in the accepted target submissions matched the model's submitted arguments. Two names recurred across the two boards. |

**Paired follow-ups on the integrated host.** The target accepted one save and one model-issued next-board call per run. The marker from each original chat, the receipt from that panel and the target session agreed at both boundaries. Neither peer's word or target session appeared in the other's timeline. Each pair of turns used a single provider thread, and the two conversations had distinct threads.

| Condition | Run and provider thread | Opening turn → follow-up turn | Target result → visible board |
| --- | --- | --- | --- |
| Healthy | `eaa13cedabd26884a7599f22ce020deb` / `01a261ec-8432-7753-8f80-e5a98f97ee3d` | `01a261ec-8493-7170-b2a0-3d7cd05a505a` → `01a261ec-9843-7101-bbbe-96a00e1ecdfb` | `60b8b21e3c8b0eef` → `60b8b21e3c8b0eef`, passed |
| Deliberately stale | `02357368bc89d5897d9a1283a7296fc9` / `01a261ec-84c6-7763-aa04-70318d334477` | `01a261ec-8521-71a1-9446-aaa06098840f` → `01a261ec-a10c-7851-85b3-de6932701ff5` | `5665add2e7a8be32` → `67f9d496ac56eddb`, failed only at visible update |

A separate host process reproduced both verdicts in runs `216685b02f52621c1a44a3c9bac3646c` and `d584e7e993f3b96b7d51dd0b2df8a569`. In a disposal check on the staged lifecycle, deleting one run returned 204 and its events returned 404. Its peer's events still returned 200 with only the peer run ID.

## Earlier checks and regressions

| Run | Observed outcome |
| --- | --- |
| Real naming journey `d2aaa7e874632d34c43f2e9bb191d587` | The resource advertised by Tasting Loops matched the browser response byte for byte (SHA-256 `2bbae67a86d0bafec32e9bd0f8b9a2018ea0d37412875877e2baa98aca4b1c88`). The iframe initialized at host event 17. Three writers and six judges completed before the target accepted the first batch, call 415. |
| Same run, target session `4762d23c87fc4de6b29f9a26b8cfab60` | The visible round contained **Duet Trim Knob, NimbleLab, TrimBit**. A single submitted rank (host 146, target 418) changed the human count from 0 to 1. The next board displayed **TrimGear, Trim Duet Cog, Tandem**, which matched the names in target submission 609. This path used same-turn lookahead and emitted zero panel follow-ups. |
| Healthy follow-up `909a96c8a543235e23294e4843ec4a97` | Panel request 23, chat 24, acknowledgment 25, assistant tool call 35. The target accepted the original word and this panel's new receipt. The displayed board changed from `20b401c46de2beef` to the target's `fcc50f3fafe9f927`. |
| Deliberately stale follow-up `9f589ce682c9a6166614e25bc48cb595` | Panel request 26, chat 27, acknowledgment 28, assistant tool call 35. The iframe received the target's `0d8276a1da30f55d` while the displayed board remained `e04302d40ee6ba15`. The first failed check was the visible result. The peer run's board remained unchanged in both directions. |

**Real panel follow-up and recovery.** On guarded responder commit `0ef24cb`, manual-continuation run `b8fae2249ff46204a02d163cd7f43a3c` offered only the actual opener for its first turn. The real widget sent “Generate three names.” at event 39 with a separate session and batch block. The host routed both to chat at 40, and the real assistant claimed that batch at 72. The target accepted three writers' names and six judges' scores in call 1801, and a single rank in call 1805. The assistant stopped before refilling. The probe captured the stall, then clicked the widget's own retry button. Its second follow-up reached chat at 185, the assistant called `taste.feedBatch` at 213, and the target accepted `taste.submitFeed` in call 1985. The second visible triple matched that submission. Two names recurred across the two boards. This run required a manual refill.

**Isolation and submission checks.** Independent execution of the onboarding adapter check discovered 13 tools, read 49,861 bytes from the advertised resource, reproduced the same session on reopen and observed two different session and batch IDs on fresh connections. The conversation guard regression rejected a modified score, a different session and an attempted parent submission after worker failure. Each browser proof used a new context.

Two earlier real runs exposed integration failures. On `ec5f4502a8d07fe5d7c07a09883683e6` the assistant finished with zero tool calls. On `885635df8beeb33c6c31ff2b75e7473b` the real widget initialized and the target delivered a plan, but nine-worker delegation failed and there was no first board. Neither run counted as a successful naming journey.

These results cover the local host, conversation and target. The browser driver was Playwright. They provide no evidence of native ChatGPT panel behavior, an outer-plugin invocation, remote reachability or GPT Computer Use.
