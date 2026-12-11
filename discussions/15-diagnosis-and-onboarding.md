# Why draw.io felt easier than a new plugin

The draw.io demo started after onboarding had already happened. We pinned an upstream revision, launched healthy and deliberately broken copies, and registered a separate scenario and browser test for each. The test supplies both customer messages, the opening tool, the diagram selector and the expected node order. The responding model calls the real tool and the browser observes the real panel. [Setup](../examples/drawio/README.md) · [Test plan](../examples/drawio/drawio-broken.plan.json)

In the broken copy, the widget ignores later inputs and results after its first successful diagram. On the second turn the tool returned a diagram with **Approve** between **Review** and **Refund**, but the screen still showed the three original nodes. The tester recorded that mismatch. The recommendation to apply later results to the mounted diagram is written into the diagram check. The demo established a reproducible UI failure. It did not discover the target, design the test or edit the widget autonomously. [Injected change](../examples/drawio/stale-diagram.patch) · [Checker](../tester/plan.py) · [Paired evidence](../examples/drawio/evidence/tester-pair.json)

## What happens for a new bug report

The tester runs registered checks. Previously the skill was described as starting when the creator supplied a repository or endpoint and a journey. A request that began with a symptom could fall between catalog discovery and the local setup guide. The revised server instructions, discovery response and onboarding skill connect those steps.

| What the creator brings | What the agent should do |
| --- | --- |
| A failed run | Inspect its screenshot and first failed check. Reuse the existing evidence. |
| A plugin and symptom covered by an existing check | Launch that check and show the run in the viewer. |
| A new interaction on a connected plugin | Reuse the disposable target and register a check for the requested visible behavior. |
| An unfamiliar plugin | Use the supplied checkout or test endpoint. Ask for its location only if missing. |
| A request to fix the bug | Reproduce it, edit the responsible source, rebuild and rerun the same check. Report both outcomes. |

The installed tester can run and report registered journeys. A workspace agent with source and setup tools handles connection, registration and edits. If the current conversation has only remote tester tools, it returns a ready-to-send task containing the original issue. The creator still transfers that task to the workspace agent; automatic cross-agent dispatch would be a separate capability. [Packaged skill](../tester/plugin-diagnoser-plugin/skills/creator-onboarding/SKILL.md) · [Workspace agent guide](../docs/agent-setup.md#bring-your-own-plugin)

## Verification and next acceptance check

Ten existing routing and scenario tests passed, including the expanded handoff assertion, and the packaged skill passed validation. Two direct MCP checks covered an unfamiliar calendar bug and a new PDF-export request on draw.io. Both preserved the original wording, returned the workspace task, and created no unrelated run. These checks cover the protocol handoff. A fresh native ChatGPT conversation completing a previously unseen plugin repair is still unverified.

For the next acceptance test, give the agent a real unfamiliar checkout and one symptom, without a prepared scenario. Count success when it returns a screenshot of the reported failure and the same check passing on the repaired build. Record exactly where the creator had to intervene.
