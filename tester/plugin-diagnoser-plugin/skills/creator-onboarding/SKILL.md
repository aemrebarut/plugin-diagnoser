---
name: creator-onboarding
description: Use when a creator gives a local coding agent a plugin repo or test MCP URL and a visible customer journey. Set up a disposable target, run the browser test, and return evidence and a diagnosis.
---

# Onboard a creator's widget

Start with what the creator said in ChatGPT: which plugin, which action, and what they expect to see. If a configured journey covers that request, use it in the conversation; do not ask for test commands, scenario IDs or setup inputs. If the plugin or check needs onboarding, work from **the plugin repo or test MCP URL**, and **what a customer should do and see**. As their local coding agent, own checkout, setup, registration, the browser run and the report. Infer launch commands, opener names and arguments, resource URI, selectors, ports and checks from the project and discovery. Ask the human only for unavailable test credentials or business expectations you cannot infer.

From a clean machine clone `https://github.com/aemrebarut/plugin-diagnoser.git`. Work from its root. The detailed runbook covers prerequisites, a tested healthy/broken OpenAI dice control, and complete service commands with isolated ports. Follow its **Bring your own plugin** section for the provided target. [Creator and agent runbook](https://github.com/aemrebarut/plugin-diagnoser/blob/main/docs/agent-setup.md)

A local agent can read the creator's repo, start services and write files. If you are in a ChatGPT conversation with only the installed tester tools, operate an already registered scenario. For a new target, give the local coding agent the two inputs and runbook; resume in the original conversation with the registered scenario name. The remote tools cannot clone or register a local repository.

## Inspect the project and identify the journey

1. Clone the creator's Git URL or local checkout into a separate working directory. For a supplied disposable endpoint, connect directly. Read the creator's launch docs, tool registration and resource handler. Use `rg -n 'resourceUri|outputTemplate|entrypoints|read_resource|registerAppTool|registerAppResource' <project>` to locate candidates. Identify the development Streamable HTTP route, its authentication, its state store, and its supported method of starting a fresh target session. Leave the creator's UI and live configuration unchanged.
2. Identify the user action that should open the panel and the visible outcome the creator expects. Read the opener's actual input schema. Put only tool parameters there; the customer journey belongs in the scenario's `prompt`. A target-specific session hint belongs in MCP metadata when supported.
3. Start the creator's test service with its test store. Put any bearer in an environment variable in the process that runs onboarding and the host. The scenario stores only its variable name. Keep private files and full target traces out of Git, chat and browser payloads. For Tasting Loops, use the isolated launcher below.

## Discover and run the first-open check

Requires Python 3.11–3.13 and uv. From the Diagnoser checkout, use the actual test URL, goal and expected outcome. Choose a new local output path.

```sh
uv run --script onboarding/start.py connect http://127.0.0.1:8000/mcp \
  --auth-env PLUGIN_DEV_TOKEN --goal 'Open the scheduling panel' \
  --expect 'An editable calendar appears' --out /tmp/calendar-scenario.json
```

Omit `--auth-env` for an unauthenticated test endpoint. Discovery uses an advertised model-visible thread opener if unique, or the sole model-visible widget tool. When the choice is ambiguous, the command lists the candidates; supply `--open TOOL`. If the schema requires values, add `--args '{"field":"value"}'` using actual schema fields. Store credentials in the connection environment, never in opening arguments.

The check initializes MCP, pages through tool descriptors, validates the opening arguments, reads the exact advertised URI, checks the returned MIME and nonempty HTML, and calls the selected opener once. On success it reports the tool count, URI, byte length, SHA-256 and successful tool call, and writes the scenario. A tool-level error fails the check even if HTTP succeeded. To repeat it in a new target session, run:

```sh
uv run --script onboarding/start.py check /tmp/calendar-scenario.json
```

## Register, drive and report the visible journey

1. Write a local tester plan with the same `scenario` string as the generated host scenario's `name`, the creator's `request` and ordered `checks`. Use the real opener and caller in the first check. Use an actual widget control, a CSS outcome selector and the exact expected text for a click check. Inspect `examples/openai-dice/openai-dice.plan.json` for a click and its visible result or `tester/examples/followup.json` for a receipt/visible-field check. Keep credentials server-side.
2. From the checkout install `host/requirements.txt`, `onboarding/requirements.txt` and `tester/requirements.txt` in a Python 3.12 environment. The host needs an authenticated Codex CLI and the browser service needs Chrome or installed Playwright Chromium. Start the target using its test settings. Start `python -m host --port HOST_PORT --scenario SCENARIO_FILE` with the test bearer available to the host. Then start `python tester/service.py --port TESTER_PORT --host-url HOST_ORIGIN --plan PLAN_FILE --artifacts ARTIFACT_DIR`. For multiple planned targets use repeatable `--route HOST_ORIGIN PLAN_FILE`. Replace the uppercase terms with real local values; the runbook supplies runnable examples.
3. In another shell, set `PD_TESTER_URL` to that tester origin and start `uv run --python 3.12 --script tester/plugin-diagnoser-plugin/server.py --http-port OUTER_PORT`. The outer server's inline dependencies keep its MCP SDK separate. Use the printed addresses from the runbook. Only this outer MCP endpoint belongs behind the private ChatGPT tunnel. Use a new disposable backend session or test account for each run. Browser teardown alone does not reset target data.
4. Use a local MCP client, or mention the installed private tester in the **original ChatGPT conversation**. Call `create_run(request, scenario)` once and immediately `open_viewer(run_id)` there. Keep that same run ID. Start the requested driver with `drive_run`; choose Playwright explicitly for a repeatable regression, or use the API computer driver when requested and configured. Watch the live Pending/Checking/Passed/Failed steps, expected/observed values and runner image. For external desktop Computer Use, preserve the native trace and browser witness.
5. Poll `run_results(run_id)`. Read the first missed check, the associated tool request/receipt and the actual screenshot. Give the creator the outcome, driver, run ID, screenshot and minimal evidence-backed repair. If the native panel stays blank, return the available result image and open the **same run's** watch URL on the tester machine. Mark it external. If only archived evidence survives, label it recorded. Close with `close_run(run_id)` after inspection. Preserve the scoped local result and timeline for a rerun after the fix.

## Handle a nonstandard target

The existing adapter expects MCP Streamable HTTP, a model-visible opening tool advertising a `ui://` HTML resource, and a supported widget bridge. It accepts loopback HTTP or test HTTPS and an optional bearer environment variable. Prefer an existing test transport if one is available. A stdio-only or legacy SSE target may need a thin server-side transport adapter; preserve its actual schemas, calls, errors and resource bytes. A site preview without a registered widget can only prove website behavior until the creator's actual HTML is exposed as an MCP resource. For a native-only API or unavailable host capability, record the exact missing method/behavior and report unsupported, unless a scoped adapter preserves the contract. Identify adapted behavior in the result. Never simulate the successful business outcome.

## Run the real Tasting Loops example

In one terminal, point this command at a local Git checkout of Tasting Loops:

```sh
python3 onboarding/demo.py /path/to/tasting-loops
```

The launcher exports committed source to a fresh owner-only temporary directory, generates a test bearer, starts the upstream Work server on a kernel-assigned loopback port, and writes paths for the scenario, environment file and target trace. For a repeatable build, pass `--ref COMMIT`. It uses private SQLite files and the actual assembled widget. It reads no live target database or bearer. Leave the process running for the demo. In a second terminal, substitute the **printed directory**:

```sh
demo=/path/printed/by/the/launcher
. "$demo/target.env"
uv run --script onboarding/start.py check "$demo/scenario.json"
uv run --script onboarding/verify_demo.py "$demo/scenario.json"
```

Use the generated scenario. The tracked `examples/tasting-loops.json` is the launcher's template; port zero is a placeholder. The optional `verify_demo.py` check verifies the content hash, reopens the same session, compares a second fresh session and sends one invalid opening argument to exercise error reporting. `taste.panel` accepts `{}` and an optional `requestId` in Work mode. Its first result should contain a session and prepared batch. The assistant in the hosted conversation must claim the batch, carry out the returned assignments, and submit the real result before the first board can appear. Avoid substituting the tester or a fixture for the responding assistant.

For acceptance, observe three visible names, both placements, one accepted `taste.rank` receipt for the correct round, and a different visible three-name board in the same session. The first-open check alone verifies the MCP boundary. Report iframe initialization, board rendering, browser control and native ChatGPT separately using evidence from the corresponding host or tester run.

To stop the launched process, press Ctrl-C in its terminal. Keep the printed directory while reviewing evidence; remove that specific temporary directory when the demo and review are finished. Neither stopping the server nor opening a new browser context erases stored sessions.

## Diagnose the first failed step

| Step | What to inspect |
| --- | --- |
| Scenario or authentication | JSON syntax, exact URL and the environment of the server process. A 401/403 on initialize points to the bearer or its scope. |
| Initialize or tools/list | Reachability from the host, exact POST route, MCP transport, tool registration and pagination. |
| Discovery or opening arguments | The tool's model visibility, advertised ui:// URI, thread entrypoint and input schema. Select a specific opener or correct its arguments. |
| resources/read | The exact descriptor URI, matching response URI, nonempty HTML text and HTML MIME type. A separate preview URL does not prove resource retrieval. |
| First open | Tool name, test permissions, input validation and private target trace. Keep response bodies containing user data out of the report. |
| MCP succeeds but the panel stalls | Hand off the URI/digest, last successful receipt, expected next event and screenshot if available. Check host initialization, tool-result delivery and assistant continuation. |

## Verify the selected browser driver

Before claiming Computer Use coverage, run the [driver onboarding and one-message check](https://github.com/aemrebarut/plugin-diagnoser/blob/main/onboarding/computer-use.md). Configure credentials only for the API-backed driver. For ChatGPT's built-in Computer Use, provision a visible disposable Chrome tab and provide the exact native prompt after the read-only observer reports READY. Keep the real actor's trace, the matching composer event, and the before/after screenshots under the same run ID. Record the API and native verdicts separately.
