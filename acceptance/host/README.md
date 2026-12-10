# Independent host acceptance

These probes type into a fresh browser context and click the registered panel. The Playwright driver never calls a target tool, posts a bridge message or fills in a model result. It compares the visible panel with the host timeline and a separate log from the target process. A pass describes behavior in the local host. The outer ChatGPT plugin, GPT Computer Use, remote viewing and native ChatGPT rendering need separate evidence.

## Run the real Tasting Loops journey

Start the disposable Work target and the integrated host using the [onboarding skill](../../skills/creator-onboarding/SKILL.md). Install the host and onboarding requirements in the same Python environment. The responding assistant requires a working authenticated Codex installation. Use the trace from the same disposable target as the host. Only the host needs the target's credentials.

```sh
uv run --script acceptance/host/probe.py tasting-loops \
  --host http://127.0.0.1:8876 --trace "$demo/trace.jsonl" --channel chrome
```

The probe checks the target's SHA-256 against the HTML delivered to the sandboxed iframe. It checks the initialization exchange, three distinct visible names, a matching first batch and worker count, two placements, a single accepted widget rank, a one-step increase in human count, and a different three-name board for the same target session. Both visible triples must match the names in accepted model-issued submissions. Ordinary Work lookahead can supply the second board without a panel message. The report counts observed panel messages separately.

To exercise the real widget's **Continue in ChatGPT** button, launch the test-only host below in place of the usual host. Set `PYTHONPATH` to the integrated checkout. This control permits only the real opener to execute on the first turn, leaving a pending batch for the button. Subsequent turns use the full tool catalog. The target, model, HTML, and all successful responses are real.

```sh
PYTHONPATH="$PWD" python acceptance/host/open_only.py --scenario "$demo/scenario.json" --port 8878
```

Run the same Tasting Loops probe with `--host http://127.0.0.1:8878 --panel-continue`. It also requires the widget's acknowledgment, both text blocks in the conversation, and a successful assistant claim with the session and batch IDs sent by the panel. This run requires an automatic refill after Save. To test recovery separately, add `--retry-refill`. If the assistant stops and the actual widget offers **Retry pending naming batch**, that mode captures the stall before clicking the button once. A successful recovery is labeled `passed_with_manual_refill`.

## Run the healthy and deliberately stale follow-ups

1. Run `uv run --script acceptance/host/fixture.py`. Leave the process running and note its printed private directory.
2. In a second terminal, set `fixture` to that directory and start the combined host with `python -m host --scenario "$fixture/scenario.json" --port 8879`.
3. Run the paired probe from another terminal.

```sh
uv run --script acceptance/host/probe.py followup \
  --host http://127.0.0.1:8879 --trace "$fixture/trace.jsonl" --channel chrome
```

This small target requires the earlier customer's verification word and the newly saved panel receipt before it releases the next board. Two sessions are open together. Each gets its own random word, session, receipt and board. The probe checks that the peer board stays unchanged and its session ID never appears on the active run's timeline.

The deliberate fault is one checkbox in the fixture panel. In that run, the iframe receives the new target result but keeps displaying its first board. The control succeeds only when it detects that specific visible failure after the widget received the acknowledgment, the real assistant invoked the tool, and the target accepted the call. A setup failure, a model error or an absent notification fails the test.

Every invocation prints a private local directory containing per-run JSON and screenshots. A failed invocation exits nonzero. Use `--timeout SECONDS` for the per-checkpoint deadline. Omit `--channel chrome` to use Playwright's installed Chromium. [Recorded checks](results.md)
