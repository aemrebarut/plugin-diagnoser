---
name: creator-onboarding
description: Connect a creator's existing MCP Apps widget to Plugin Diagnoser, verify its real opener and HTML, and hand a local test scenario to the host.
---

# Onboard a creator's widget

Work from the Plugin Diagnoser repository root. The deliverable is a server-side scenario file and the first-open evidence for the creator's existing panel. The host consumes that file when it creates a run. Use a disposable backend or an account the creator provides for testing. The opening check calls the real tool and can create backend state.

In ChatGPT, confirm the operator has a local Plugin Diagnoser checkout on the machine serving the tester. When only the four remote tester tools are available, the operator runs the shell commands below in that checkout and reports the redacted check output. The tester tools operate already-configured scenarios. Keep the test credential on that machine.

## Inspect the project and identify the journey

1. Read the creator's launch docs, tool registration and resource handler. Use `rg -n 'resourceUri|outputTemplate|entrypoints|read_resource|registerAppTool|registerAppResource' <project>` to locate candidates. Identify the development Streamable HTTP route, its authentication, its state store, and its supported method of starting a fresh target session. Leave the creator's UI and live configuration unchanged.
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

Pass the scenario path and the name or private file location of its environment variable to the host operator. Have them load the environment **server-side** before starting the host. The host imports `onboarding.target.Target`; install `onboarding/requirements.txt` in its Python environment. Construct one target per browser run and `await target.aclose()` on teardown. Each target keeps its own MCP transport and supplies a unique `openai/session` hint. Confirm that the creator's backend actually isolates its data by session or supply a separate disposable account/store for each test.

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

Before claiming Computer Use coverage, run the [driver onboarding and one-message check](../../onboarding/computer-use.md). Configure credentials only for the API-backed driver. For ChatGPT's built-in Computer Use, provision a visible disposable Chrome tab and provide the exact native prompt after the read-only observer reports READY. Keep the real actor's trace, the matching composer event, and the before/after screenshots under the same run ID. Record the API and native verdicts separately.
