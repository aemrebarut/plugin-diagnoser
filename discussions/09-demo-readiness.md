# What remains after the Tasting Loops test

**Recommendation:** Finish one creator-to-report rehearsal before expanding host coverage. The demo is successful when a creator asks the tester plugin in ChatGPT to run a journey, watches the correct browser run, and receives a result tied to what actually appeared in that run.

| Capability | Where we stand |
| --- | --- |
| Open a real plugin and use it | Verified locally with Tasting Loops. The mock loads the registered widget, uses a real responding Codex session, accepts text follow-ups, and shows public assistant messages and expandable tool calls. The first board, one saved rank and a changed board were verified with Playwright. |
| External assets and APIs | Integrated and browser-tested for declared origins. External JavaScript, CSS, images and a successful API read were observed. A rejected preflight and an undeclared origin stayed blocked. These checks used a synthetic plugin. [Browser receipts](../acceptance/compat/README.md) |
| Inline and side panes | Shipped as user-controlled layouts. Switching preserves the already-mounted iframe and a partial placement. This is separate from a widget asking the host to resize itself or change display mode. |
| Widget state after remount | Prototype only. Its four isolated slots passed the browser checks. The production bridge still needs an instance identity and must restore the correct state before the widget reads it. |
| Other host APIs | Widget-requested resizing, model-context updates, legacy window.openai compatibility, files, modals and host approvals are outside current production coverage. The bridge records unsupported methods. We have no measured percentage for plugin compatibility. [Extension assessment](08-host-extension-options.md) |

## Demo finish line

1. **Start in the creator’s ChatGPT conversation.** Invoke the installed tester, keep its run ID, and have built-in Computer Use drive the interactive Chrome tab. For Tasting Loops, record the first board, two placements, one save and a different board in the same session. Return that run’s evidence to the original chat. Local plugin registration, the API driver, and the built-in composer check have separate receipts. A complete native outer-plugin-to-result journey still needs a receipt.
2. **Rehearse the failure story.** The deliberately stale widget already produces a same-run screenshot and a report. Show the accepted tool result beside the unchanged visible board, then show the suggested fix. A fresh recording of those two cases gives us the demo. [Failure screenshot](../tester/evidence/stale-widget.png)
3. **Release the tested revision.** The current preview runs on this Mac. Verify the revision and install instructions from the public repository. If the demo runs on a second machine, test reachability from that machine before promising a watch link.

## How to make the mock feel closer to the reference

The screenshots show a conversation first. The widget appears at the turn that opened it. The composer stays within reach, and docking gives the same widget its own column. The earlier preview at port 55560 used the old split workspace. The current preview at port 64335 opens inline and has a docking control. Both layouts omit the left sidebar.

The remaining visual difference comes mainly from the host shell. The reference uses a short title and gives the transcript and composer most of the window. Our test brief, run ID and event summary still compete for that space. The first pass tightened the header and transcript width, softened the customer message bubble and gave the composer more room. The next structural change is to put the full test brief and run metadata in the expandable timeline, leaving the current task and live work visible in the conversation. Keep the Plugin Diagnoser identity and the creator’s actual widget.

**Acceptance:** Compare the same three states at the same viewport: waiting for the assistant, widget inline with a partial placement, and widget docked. The composer and work indicator should be easy to find in each. Switching layouts must preserve the placement and produce zero additional submissions. For compatibility work after the demo, implement bounded widget-requested resizing first, then choose state or model context according to the next creator plugin’s actual needs.
