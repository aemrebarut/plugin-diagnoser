# Chat workspace visual verification

The mock host uses a compact scenario heading, a right-aligned customer bubble, plain assistant replies, and a multiline composer. The plugin runs inside its own iframe. The host shows input readiness, panel connection, and the latest event separately. The timeline starts collapsed. On phones the section links stay at the top and the composer stays reachable at the bottom. In short landscape viewports both return to normal page flow.

## Live run

Playwright captured the combined host on port 8886 on December 10, 2026, using Chrome 157.0.8103.81. The run ID is `d35c148b0f4b84d979071461f4af5f5e`. The host served the UI worktree's stylesheet byte-for-byte. No HTML, events, or iframe content were injected.

The mouse-operated Send button submitted the request. The responding assistant called `taste.panel` at event 10. The target returned successfully at 11, the host published the resource at 12, and the widget completed initialization at 17. The assistant called `taste.submitBatch` at 148, the target returned success at 149, and the host published the update at 150. The browser showed **Duet Dial Trim Jig**, **DuetJig**, and **ProofLab**. The trace contained zero `taste.rank` calls during verification.

| Capture | What is visible |
| --- | --- |
| [Desktop](host-desktop.png) | 1440 × 900, conversation, composer, connected board and collapsed timeline |
| [Mobile](host-mobile.png) | 390 × 844, conversation, top of the board and docked composer |
| [Mobile after the Panel jump](host-mobile-panel.png) | 390 × 844, real candidate names, ranking rows, navigation and composer |

## Interaction checks

| Browser viewport | Layout | Iframe dimensions | Page overflow |
| --- | --- | --- | --- |
| 1440 × 900 | Side by side | 642 × 609 | 0 px |
| 768 × 1024 | Side by side | 341 × 733 | 0 px |
| 760 × 900 | Stacked | 726 × 539 | 0 px |
| 390 × 844 | Stacked | 356 × 503 | 0 px |
| 320 × 640 | Stacked | 286 × 370 | 0 px |

- The mobile Panel link moved to the real widget. The Send control stayed within the viewport at each stacked width.
- The latest-event link opened the timeline with Enter. Space toggled its native summary. The focused event list scrolled with the End key.
- Shift+Enter inserted a newline into the draft. The textarea grew from 44 to 68 pixels, capped at 128 pixels, and returned to 44 pixels after clearing. In a separate disposable local host run, Enter submitted one message and cleared the draft in mobile emulation.
- axe-core 4.11.1 reported zero WCAG 2 A/AA and 2.1 AA rule violations in the host shell at 1440 and 390 pixels, with the timeline both open and closed.

## Repeat the capture

Make the Node `playwright` package and its Chromium browser available. Pass a dedicated populated run on the local host. Opening the page mounts the widget and records its normal initialization and polling. The capture script operates host navigation only.

```sh
node design/capture.cjs http://127.0.0.1:8886/runs/RUN_ID /tmp/pd-ui-capture
```

Use `PD_BROWSER_CHANNEL=chrome` for installed Chrome. Set `PD_PANEL_TEXT` to an exact visible board label to wait for a particular board. The recorded capture waited for `ProofLab`.

## Evidence limits

These captures establish appearance, input behavior and first-board rendering in the local host. Physical phones, software keyboard behavior on iOS and Android, screen-reader speech, native ChatGPT, remote computer control, rank submission and the next board were outside this check. The automated accessibility scan covered the host shell and excluded the customer iframe. Port 8919 returned HTTP 404 for the stylesheet, so the screenshots use the independent disposable run on port 8886. The live Tasting Loops service and target UI source were untouched.
