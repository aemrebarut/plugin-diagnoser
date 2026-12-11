# Plugin Diagnoser

The outer plugin takes the creator's journey, asks the local host for a run, and opens its URL in a fresh Chromium profile. The watch link shows screenshots of that exact page. Opening it, reconnecting MCP or polling results does not open a second customer session. The target MCP connection, credentials, responding agent and widget bridge belong to the host. Use an isolated target or disposable test account for each run.

## Local setup

Start the host with its scenario and credentials following the host and onboarding instructions. For the nonce-only control, use `python -m host --handoff-only --port 8876`. From the repository root, start the browser service in one terminal and the outer MCP in another.

```sh
uv venv --python 3.12 tester/.venv
uv pip install --python tester/.venv/bin/python -r tester/requirements.txt
tester/.venv/bin/python tester/service.py --host-url http://127.0.0.1:8876 --port 8878
```

```sh
uv run --script tester/plugin-diagnoser-plugin/server.py --http-port 8879
codex plugin marketplace add "$PWD/tester"
codex plugin add plugin-diagnoser-plugin@plugin-diagnoser-local
codex plugin list -m plugin-diagnoser-local --json
```

The bundled manifests use streamable HTTP at `http://127.0.0.1:8879/mcp`. The MCP launcher also supports stdio when run without `--http-port`. Set `PD_TESTER_URL` **on that launcher** to change the browser service address. The service defaults to installed Google Chrome. Alternatively, install Playwright Chromium with `tester/.venv/bin/playwright install chromium` and set `PD_CHROME_CHANNEL=chromium`. Set `PD_HEADED=1` before service startup for a visible local browser window.

## Running a test

1. Call `create_run` with a plain-language `request` and the configured `scenario`. The result contains a run ID, an explicit set of checks, customer instructions and a watch URL. Use `handoff` to generate a unique nonce or `tasting-loops` for the naming, ranking, saving and next-board journey.
2. Call `drive_run` with the same `run_id`. The default driver uses the OpenAI Responses computer tool. Set `OPENAI_API_KEY` and a computer-capable `PD_COMPUTER_MODEL` **on the browser service** to enable it. The service sends screenshots of the disposable page to the model and executes returned input actions on that page. Missing credentials produce a blocked result with an empty actor list. Explicitly select `driver="playwright"` for the scripted alternative.
3. Poll `run_results`. Progress requires observable events and visible outcomes. For Tasting Loops, the tester correlates the visible names with the target session and round, checks the rank receipt against both submitted placements and the human count, and waits for a different visible board. The customer driver only uses page controls.
4. For a failed run, read `failureReport` or open the watch link. The report identifies the last verified and first missed checks, explains the evidence, suggests repairs, and links the failure screenshot and ordered timeline. If the browser disappears, it labels the last available screenshot and its step. The complete terminal result and timeline are saved under `runs/tester/<runId>/`. Call `close_run` to release the active browser profile and the host target connection. Recorded terminal evidence remains readable at its watch link while the tester service is running.

For a new test on an already connected target, call `register_journey(target)` for its plan template, then `register_journey(target, plan)` with the desired prompts, actions and visible assertions. Use the returned scenario with `create_run`. Plans persist in `journeys.sqlite` under the tester artifacts directory. To add another locally configured scenario at startup, pass `--plan path/to/plan.json` at tester startup. [The example](examples/followup.json) requires a real assistant opening receipt, a visible board matching that receipt, a widget save, an assistant follow-up and a visible next board matching its receipt. Its Playwright clicks are confined to controls in the run's widget. The GPT driver follows the creator's journey.

## Access and evidence

The browser service, MCP server, watch link and per-run CDP endpoint are loopback-only. The operator's `observer.json` supplies the CDP URL and exact target URL for an independent Playwright observer. CDP grants input access and belongs on the operator machine. Only the screenshot view goes to a viewer. A remote ChatGPT client needs a supported local executor or authenticated connectivity to the MCP server and a reachable watch URL. Local Codex registration and MCP transport verification are separate from native ChatGPT invocation.

[Verification receipts](evidence/README.md) cover the healthy naming journey, deliberately stale widget, local tool invocation and independent canary. To repeat the browser checks without calling a model, run a handoff-only host and start the tester with `--timeout 8`. Run the verifier against that dedicated service.

```sh
tester/.venv/bin/python tester/verify_handoff.py http://127.0.0.1:8878
```

The verifier creates three disposable runs. It checks a healthy handoff, a dropped visual transcript update, and a lost customer page. Each failure must return the same report over HTTP and on disk, and display its accurately labeled screenshot in the watch page.

For a real model-driven smoke test or a native desktop handoff, follow [Computer Use onboarding](../onboarding/computer-use.md) before starting a full plugin journey.
