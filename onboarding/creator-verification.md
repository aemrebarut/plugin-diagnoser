# Creator onboarding verification

Rehearsed on December 10, 2026 from a fresh **public GitHub clone** at runtime revision `946db61`. The two OpenAI builds were fetched and compiled from the pinned source; both first-open checks discovered 12 tools and retrieved the advertised widget. The walkthrough ran real Node targets, two Codex-backed hosts, the tester, desktop Chrome in headless mode, and the outer MCP server. All rehearsal services used separate loopback ports and were stopped afterward.

| Fresh check | Observed |
| --- | --- |
| Healthy dice via local tester HTTP | Playwright rolled 6; the target returned six sides, and the visible label became “on a d6.” Passed. |
| Intentionally broken dice via local tester HTTP | Playwright rolled 1; the target returned six sides, and the visible label became “on a d20.” The second check failed and saved a screenshot. |
| Bring-your-own workflow | Supplied the healthy test URL as a new target, generated and rechecked a fresh scenario, registered its renamed plan on another host/tester pair and rolled 1. The visible d6 check passed. |
| Outer MCP and live diagnosis | On a fresh broken run, a local Streamable HTTP client discovered five model-facing tools, retrieved the registered viewer HTML, called `open_viewer` before driving and verified its ready-frame PNG. The app-only read reported expected d6 / observed d20 **while running**. The final result contained the same recorded PNG as the terminal viewer reply. The run was closed. |
| Evidence and delivery | Same-run external watch and timeline URLs returned successfully. Terminal screenshots, tool receipts, actors and expected/observed values were checked. The two-card crop shows the supplied frozen recording build at `767f432`; the running-mismatch crop shows an earlier layout. The healthy/broken panel pair comes from the existing browser evidence. No pixels were synthesized. |

**Documentation checks:** Rendered the README, verification record, dice example, private quickstart and bundled skill. Checked the local links and destination anchors, decoded all four embedded images in Chromium, and syntax-checked their shell blocks with Bash. The twelve distinct external documentation URLs returned HTTP 200. The new README section anchors were checked against this source; publication belongs to the repository owner.

This walkthrough verified local macOS execution and Playwright input. It did not install a native private plugin, create a tunnel, verify ChatGPT's inline paint, run either Computer Use driver, or test Linux, Windows, another creator's credentials, or a nonstandard adapter. The registered viewer and an HTTP 200 from a watch page each cover a different boundary than native rendering. [Independent local viewer review](../acceptance/live-view/README.md) · [Earlier API Computer Use handoff](../tester/evidence/api-computer-use.json)
