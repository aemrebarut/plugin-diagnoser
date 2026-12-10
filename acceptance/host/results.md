# Recorded checks on December 10, 2026

All inputs came through Playwright on the local host. The Tasting Loops launcher used a disposable copy of upstream commit `2b915df` and a separate SQLite database. The fixture checks used a separate MCP server. Numbers prefixed with “target” refer to that server's own evidence, independent of the host timeline.

| Run | Observed outcome |
| --- | --- |
| Real naming journey `d2aaa7e874632d34c43f2e9bb191d587` | The resource advertised by Tasting Loops matched the browser response byte for byte (SHA-256 `2bbae67a86d0bafec32e9bd0f8b9a2018ea0d37412875877e2baa98aca4b1c88`). The iframe initialized at host event 17. Three writers and six judges completed before the target accepted the first batch, call 415. |
| Same run, target session `4762d23c87fc4de6b29f9a26b8cfab60` | The visible round contained **Duet Trim Knob, NimbleLab, TrimBit**. A single submitted rank (host 146, target 418) changed the human count from 0 to 1. The next board displayed **TrimGear, Trim Duet Cog, Tandem**, which matched the names in target submission 609. This path used same-turn lookahead and emitted zero panel follow-ups. |
| Healthy follow-up `909a96c8a543235e23294e4843ec4a97` | Panel request 23, chat 24, acknowledgment 25, assistant tool call 35. The target accepted the original word and this panel's new receipt. The displayed board changed from `20b401c46de2beef` to the target's `fcc50f3fafe9f927`. |
| Deliberately stale follow-up `9f589ce682c9a6166614e25bc48cb595` | Panel request 26, chat 27, acknowledgment 28, assistant tool call 35. The iframe received the target's `0d8276a1da30f55d` while the displayed board remained `e04302d40ee6ba15`. The first failed check was the visible result. The peer run's board remained unchanged in both directions. |

Two earlier real runs exposed integration failures. On `ec5f4502a8d07fe5d7c07a09883683e6` the assistant finished with zero tool calls. On `885635df8beeb33c6c31ff2b75e7473b` the real widget initialized and the target delivered a plan, but nine-worker delegation failed and there was no first board. Neither run counted as a successful naming journey.

These results cover the local host, conversation and target. The browser driver was Playwright. They provide no evidence of native ChatGPT panel behavior, an outer-plugin invocation, remote reachability or GPT Computer Use.
