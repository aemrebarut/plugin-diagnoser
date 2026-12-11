# Agent guide: connect a plugin and test a customer journey

The creator starts with a request in ChatGPT. If their plugin and journey are already configured, run the test there. For a new check on a connected target, use the installed registration tool. Use the local setup guide when the plugin itself needs connecting. Run commands from the repository root.

For first-time setup, use the repository or test MCP URL and the outcome the creator described. The coding agent handles the remaining setup. Start with the dice control below if you want a known pass and a known failure; for an existing target, complete the environment setup, skip the dice build, then follow [Bring your own plugin](#bring-your-own-plugin).

| Component | Responsibility |
| --- | --- |
| Creator's MCP server | Advertises the real tools and widget HTML; stores any application data in a disposable backend. |
| Mock host | Runs a real responding assistant, calls the target, and loads its registered widget into a sandboxed iframe. One host per configured scenario. |
| Tester service | Gives each run its own Chrome context, drives the customer journey, observes changes, and serves a read-only watch page. |
| Outer tester MCP server | Exposes run creation, viewer, driver, results and cleanup to the original conversation. The viewer reads the tester's browser; its controls do not operate the creator's widget. |

## 1. Prepare a clean checkout

These shell blocks use **Bash on macOS or Linux**. All run data goes into the checkout's ignored `runs/creator-demo/`. Use a fresh clone per rehearsal. The target build downloads a pinned upstream repository and its locked npm dependencies. You'll need internet access for that build and the host's Codex model.

Install Bash, Git, uv, Node.js, pnpm 9, jq, curl and Google Chrome. The verified setup used Python 3.12, Node 26 and pnpm 9.15.0. Optional Chromium alternative: after installing the tester dependencies, run `.venv/bin/playwright install chromium` and export `PD_CHROME_CHANNEL=chromium` in the service terminal. [uv](https://docs.astral.sh/uv/getting-started/installation/) · [Codex CLI](https://developers.openai.com/codex/cli/) · [pnpm](https://pnpm.io/installation)

**The assistant inside the mock runs on the host machine.** Install Codex CLI there under the OS account that will start the host. We verified CLI **0.175.0** with a ChatGPT login. The host starts `codex app-server` and uses one conversation thread per test run, including follow-up messages from the widget. Playwright operates the customer's browser in the dice walkthrough. The model needs network access throughout the run. [Conversation backend](../conversation/README.md)

Run this check in the shell that will launch the host. If the login check reports that you are signed out, run `"$PD_CODEX_BIN" login`, then repeat the check. If the CLI is installed outside your path, set `PD_CODEX_BIN` to that executable’s absolute path.

```bash
export PD_CODEX_BIN="$(command -v codex)"
"$PD_CODEX_BIN" --version
"$PD_CODEX_BIN" login status
```

```bash
git clone https://github.com/aemrebarut/plugin-diagnoser.git
cd plugin-diagnoser
```

Run from that directory. For your own target, install the same environments and **skip the final dice preparation command**. Node and pnpm are needed for this particular example; other targets have their own launch prerequisites.

```bash
set -e
umask 077
demo="$PWD/runs/creator-demo"
mkdir -p "$demo"
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r host/requirements.txt -r onboarding/requirements.txt -r tester/requirements.txt
uv venv --python 3.12 "$demo/outer"
uv pip install --python "$demo/outer/bin/python" 'mcp==2.3.0'
.venv/bin/python examples/openai-dice/prepare.py "$demo/build"
```

The two Python environments are deliberate: the target adapter uses MCP SDK 1.x and the outer launcher uses 2.x. The build prepares **openai-dice** from pinned OpenAI source and **openai-dice-broken** from a copy. Both use the same dice server. Only the second widget hard-codes the die label. Run preparation once in an empty build directory. [Upstream source and patch](../examples/openai-dice/README.md)

## 2. Start the dice targets, hosts, tester and outer MCP server

In a dedicated Bash terminal at the checkout root, run the entire block. It allocates unused loopback ports, verifies the real opening tool for both targets, and writes the two host scenarios. It leaves existing services alone. The watch page and MCP endpoint addresses appear when the tester and outer server are ready. Keep this terminal open.

```bash
set -e
umask 077
root="$PWD"
demo="$root/runs/creator-demo"
py="$root/.venv/bin/python"
dice="$root/examples/openai-dice"
"$py" - <<'PY' > "$demo/ports.env"
from contextlib import ExitStack
import socket
with ExitStack() as stack:
    for key in ("GOOD_TARGET", "BAD_TARGET", "GOOD_HOST", "BAD_HOST", "TESTER", "OUTER"):
        sock = stack.enter_context(socket.socket())
        sock.bind(("127.0.0.1", 0))
        print(f"{key}={sock.getsockname()[1]}")
PY
. "$demo/ports.env"
pids=()
stop_demo() { for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done; wait || true; }
trap stop_demo EXIT
trap 'exit 130' INT TERM
wait_port() {
  "$py" - "$1" <<'PY'
import socket, sys, time
for attempt in range(200):
    try:
        with socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=.2):
            break
    except OSError:
        time.sleep(.1)
else:
    raise SystemExit("Startup timed out; inspect the service logs in runs/creator-demo/")
PY
}
start_variant() {
  local variant="$1" target_port="$2" host_port="$3" goal
  (cd "$demo/build/$variant/mcp_app_basics_node" &&
    exec env -i PATH="$PATH" HOME="$HOME" PORT="$target_port" node \
      --import "$dice/loopback.mjs" --import tsx src/server.ts) >"$demo/$variant-target.log" 2>&1 &
  pids+=("$!")
  wait_port "$target_port"
  goal=$(jq -r .request "$dice/$variant.plan.json")
  "$py" onboarding/start.py connect "http://127.0.0.1:$target_port/mcp" \
    --open call_server_tool --args '{}' --goal "$goal" --expect 'The result says on a d6' \
    --out "$demo/$variant.json"
  "$py" -m host --port "$host_port" --scenario "$demo/$variant.json" >"$demo/$variant-host.log" 2>&1 &
  pids+=("$!")
  wait_port "$host_port"
}
start_variant openai-dice "$GOOD_TARGET" "$GOOD_HOST"
start_variant openai-dice-broken "$BAD_TARGET" "$BAD_HOST"
"$py" tester/service.py --port "$TESTER" --host-url "http://127.0.0.1:$GOOD_HOST" \
  --route "http://127.0.0.1:$GOOD_HOST" "$dice/openai-dice.plan.json" \
  --route "http://127.0.0.1:$BAD_HOST" "$dice/openai-dice-broken.plan.json" \
  --artifacts "$demo/artifacts" >"$demo/tester.log" 2>&1 &
pids+=("$!")
wait_port "$TESTER"
PD_TESTER_URL="http://127.0.0.1:$TESTER" "$demo/outer/bin/python" \
  tester/plugin-diagnoser-plugin/server.py --http-port "$OUTER" >"$demo/outer.log" 2>&1 &
pids+=("$!")
wait_port "$OUTER"
printf 'Tester: http://127.0.0.1:%s\nOuter MCP: http://127.0.0.1:%s/mcp\n' "$TESTER" "$OUTER"
wait
```

The first-open output identifies the advertised opener, widget URI, byte count and SHA-256. It proves the server returned HTML and accepted `call_server_tool({})`. Rendering and rolling are the next checks. The scenario files contain the target connections; the **plans** contain ordered tool and screen assertions. For a later restart use new scenario output paths or a fresh demo directory; discovery preserves existing files.

## 3. Run the healthy and broken journeys locally

In a second Bash terminal at the same checkout root, run:

```bash
set -e
demo="$PWD/runs/creator-demo"
. "$demo/ports.env"
tester="http://127.0.0.1:$TESTER"
run_dice() {
  local scenario="$1" created id status
  created=$(jq -c '{scenario, request}' "examples/openai-dice/$scenario.plan.json" |
    curl -fsS -H 'Content-Type: application/json' --data-binary @- "$tester/runs")
  id=$(jq -er .runId <<<"$created")
  jq '{runId,watchUrl}' <<<"$created"
  curl -fsS -H 'Content-Type: application/json' -d '{"driver":"playwright"}' \
    "$tester/runs/$id/drive" >/dev/null
  while :; do
    status=$(curl -fsS "$tester/runs/$id" | jq -er .status)
    case "$status" in ready|running) sleep 1 ;; *) break ;; esac
  done
  curl -fsS "$tester/runs/$id" | jq '{status,actors,lastSuccessful,firstFailed,comparison,failureReport,evidence}'
  printf 'Artifacts: %s/artifacts/%s\n' "$demo" "$id"
}
run_dice openai-dice
run_dice openai-dice-broken
```

Open each printed `watchUrl` on the tester machine. The healthy run should say **passed**, with Playwright as actor and “on a d6” newly visible after the click. The deliberately broken run should say **failed** on “Roll shows a six-sided die,” with “on a d20” observed. Both should have a successful opener and an app-only roll receipt for six sides. The number varies. Compare your results with the [recorded paired evidence](../tester/evidence/openai-dice-pair.json).

Local HTTP in this section exercises the browser service. To exercise the outer MCP server, connect MCP Inspector with **Streamable HTTP** at the printed Outer MCP address and follow the tool sequence below. This works without installing anything in ChatGPT. [Private installation steps and prerequisites](private-install.md)

## Bring your own plugin

Start with the creator’s words. For “Moving Friday’s meeting to Monday still shows Friday,” the browser check should move that meeting and inspect its displayed date. If the calendar is already connected, reuse its test endpoint and add this check. If the target is new, use the checkout or test endpoint already supplied. Ask for its location only if you cannot identify it.

For a connected target, call `register_journey(target)` to inspect its configured template. Set `plan.request` to the opening customer message and adapt the ordered checks, widget selectors and expected visible results. Call `register_journey(target, plan)`, then pass its returned scenario to `create_run`. The receipt can be reused across restarts of the same tester with the same artifacts directory and connected target. The original scenario and previously registered tests are preserved.

For an unconnected target with only the installed tester tools, give the creator a single message for their workspace agent. For example: “In our calendar checkout, reproduce moving Friday’s meeting to Monday. Verify the displayed date after saving. Register this check with Plugin Diagnoser and send back the scenario, tester connection, run ID and screenshot.” Include the original run ID if there is one. If the user asked for a fix, add “Find the cause in the checkout, patch it, and return a fresh run of the same check on the corrected build.” With workspace access yourself, perform these steps directly.

For a repair, compare the tool’s saved result with what the customer saw before choosing which component to change. Verify the original failure and the corrected behavior with the same action, assertion and driver against comparable fresh test data. In the report, link both runs and say what changed. When an endpoint is the only available input, return the reproduction and request the source location for the edit.

1. **Resolve the input.** For a repo URL, clone it into a separate directory. For a local Git repo, use a clean clone of the requested revision; inspect uncommitted work read-only if it is part of the requested test. Read the launch instructions, lockfile, tool registrations, HTML resource handler and storage configuration. Search for `resourceUri`, `outputTemplate`, `registerAppTool`, `registerAppResource` or `read_resource`. Use the project's actual build/start commands. Configure a disposable database, tenant or test account, test credentials and an unused port before launching. A fresh browser context alone cannot undo backend writes.
2. **For a supplied endpoint**, use the test Streamable HTTP URL directly if it is already isolated. A GitHub URL, website preview, `ui://` URI, watch page and MCP endpoint serve different purposes. The agent can infer the transport, opener, widget resource and required arguments from source and discovery. Ask the creator only for missing test credentials or an intended business outcome that code and journey cannot establish. If only a production target is available, report that writes require a disposable target.
3. **Discover and verify the first open.** Run the block below with the actual test URL and goal. The local example uses the healthy dice URL from the previous section so you can exercise the whole path unchanged. Omit `--open` for automatic selection of a unique model-visible thread opener or sole widget tool. If discovery lists several candidates, inspect the descriptors and choose the opener that matches the journey; pass its exact `--open NAME` and schema-valid `--args`. Use `--auth-env NAME` when the test endpoint requires a bearer. Load its value privately in the setup and host environments. A tools/call may create state.
4. **Write a plan.** The host scenario carries `name`, `connection.url`, optional `connection.bearerEnv`, and `open.name/arguments`. The tester plan's `scenario` must exactly match the host's `name`. Give each ordered check a unique label. First verify an assistant or widget tool receipt; then check the visible consequence. Inspect the real widget's controls and markup or accessibility names. Do not substitute a guessed label, copied preview, or a direct tool call for the customer's action.

For a new plugin, use the actual disposable endpoint, customer request and visible outcome found above. The workspace agent supplies these variables. Choose a short unique route name. Run the following from the Diagnoser checkout with its prerequisites installed:

```bash
case_dir="$PWD/runs/creator-demo/custom"
mkdir -p "$case_dir"
: "${PLUGIN_TEST_URL:?set to the disposable MCP endpoint}"
: "${TARGET_NAME:?set to the new target name}"
: "${CUSTOMER_REQUEST:?set to the first customer message}"
: "${VISIBLE_OUTCOME:?set to the expected visible outcome}"
.venv/bin/python onboarding/start.py connect "$PLUGIN_TEST_URL" \
  --goal "$CUSTOMER_REQUEST" --expect "$VISIBLE_OUTCOME" --out "$case_dir/$TARGET_NAME.json"
.venv/bin/python onboarding/start.py check "$case_dir/$TARGET_NAME.json"
```

If discovery lists several openers, rerun with the real `--open TOOL`. Supply required opening arguments with `--args JSON` and test authentication with `--auth-env VARIABLE_NAME` as needed. The scenario name is the output filename stem. Write the first plan as `$case_dir/$TARGET_NAME.plan.json`, setting its `scenario` to that same name, its `request` to the customer’s first message, and its checks to the actual actions and visible results for this plugin. For the standalone service commands below, `my-plugin` represents that chosen name.

On an existing installation, add `--route HOST_ORIGIN PLAN_FILE` to the launch configuration **of the tester serving this chat**, retaining the other routes. After applying it, check that the original connection lists the target via `create_run(request)`. Starting another tester on an unused port alone does not connect it to that chat. Use a separate tester for an isolated rehearsal or connect its outer MCP explicitly.

The [dice plan](../examples/openai-dice/openai-dice.plan.json) uses `afterClick` (Playwright locator for a real button), `selector` (CSS for the visible outcome), and `expectedText` (exact trimmed text). The check records the pre-click value and requires the text to change after a trusted click. The [follow-up example](../tester/examples/followup.json) shows a different pattern: require a successful `tool` and `caller`, compare a nonempty top-level string in `structuredContent[resultField]` with a visible selector, and use `clicks[].after` to perform an action after a named check. The plain-language request is the customer input; it does not generate arbitrary assertion code.

**Route the new scenario.** Choose three unused loopback ports for the host, tester and outer MCP. The numbers below are examples for a clean machine; change them consistently if occupied. Use the same port values in the client commands. In three terminals at the repository root, execute one line per terminal and keep them running. The host terminal also needs the target's named bearer variable if configured.

```bash
.venv/bin/python -m host --port 24760 --scenario runs/creator-demo/custom/my-plugin.json
```

```bash
.venv/bin/python tester/service.py --port 24761 --host-url http://127.0.0.1:24760 \
  --plan runs/creator-demo/custom/my-plugin.plan.json --artifacts runs/creator-demo/custom/artifacts
```

```bash
PD_TESTER_URL=http://127.0.0.1:24761 runs/creator-demo/outer/bin/python \
  tester/plugin-diagnoser-plugin/server.py --http-port 24762
```

Send the custom plan's `scenario` and `request` to the tester. Poll the result until it reaches a terminal status; use the same run ID for evidence and cleanup. To serve several hosts from one tester, use repeatable `--route HOST_ORIGIN PLAN_PATH` as in section 2. A single tester restart is sufficient to register changed routes; provision another tester on free ports if one is in active use.

```bash
tester=http://127.0.0.1:24761
plan=runs/creator-demo/custom/my-plugin.plan.json
created=$(jq -c '{scenario,request}' "$plan" | curl -fsS -H 'Content-Type: application/json' --data-binary @- "$tester/runs")
id=$(jq -er .runId <<<"$created")
jq '{runId,watchUrl}' <<<"$created"
curl -fsS -H 'Content-Type: application/json' -d '{"driver":"playwright"}' "$tester/runs/$id/drive" | jq .status
while :; do
  status=$(curl -fsS "$tester/runs/$id" | jq -er .status)
  case "$status" in ready|running) sleep 1 ;; *) break ;; esac
done
curl -fsS "$tester/runs/$id" | jq '{status,actors,firstFailed,comparison,failureReport,evidence}'
```

### When a thin adapter is appropriate

| What the creator has | What the agent should do |
| --- | --- |
| Streamable HTTP MCP and an advertised HTML widget | Use the adapter as shipped. Loopback HTTP and test HTTPS are supported. Discover a model-visible opening tool, read its resource, then check the browser. |
| stdio-only, legacy SSE-only or custom-auth server | Prefer the project's existing test HTTP transport. Otherwise a narrow test adapter can translate the transport or supply the required server-side authentication while preserving the real tool names, schemas, results and resource bytes. Record exactly which boundary was adapted. |
| Tools and a separate preview site, but no registered UI resource | Report that service discovery works and widget onboarding cannot be verified. If the creator already has the actual panel, a test wrapper can explicitly register it and advertise its `ui://` resource from the opener. Label this as wrapper coverage. |
| Widget needs a native-only bridge, a blocked capability or an undeclared external asset | Identify the missing method or origin in the timeline/browser. The host supports a subset of MCP Apps. Use a narrowly scoped equivalent only when it preserves the journey; otherwise report the capability as unsupported and use a native test for that step. Do not fabricate a successful receipt or silently relax the sandbox. |

## Watch in your original ChatGPT conversation

A local coding agent can set up the test and run it directly. To see it **inside the creator's ChatGPT conversation**, connect the outer tester on the correct machine. A loopback address pasted into a remote client points at that client. The ZIP's same-machine defaults use port 8879; the walkthrough prints a different outer port so it can run alongside other services.

1. Configure the private Secure MCP Tunnel's HTTP target to the **printed Outer MCP address**, including `/mcp`. Associate the tunnel with the intended workspace and leave its client healthy. In ChatGPT, add a custom MCP server, choose that tunnel, install the private plugin, and refresh its tools. Keep the host, target, browser service and debugging port private. The [private quickstart](private-install.md) includes authentication, both skill installs, and the separate local Codex registration workflow. [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) · [ChatGPT custom MCP setup](https://developers.openai.com/api/docs/guides/custom-mcp-server)
2. Mention the installed tester in the **original conversation**: “Test `openai-dice-broken` with Playwright. Open the dice roller and roll a d6. Open the Run viewer here before driving. Show the first failed check, screenshot and suggested fix.” For your own target, substitute the registered scenario name and customer journey.
3. The sequence is `create_run(request, scenario)` → **`open_viewer(run_id)` immediately in the same conversation** → `drive_run(run_id, driver="playwright")` → poll `run_results(run_id)` → inspect the frame and then `close_run(run_id)`. Reuse the ID from creation. The viewer shows the requested journey, Pending/Checking/Passed/Failed checks, expected and observed values, and the assigned browser. Terminal results use recorded evidence. The app-only `read_viewer_frame` helper supplies updates to the viewer.
4. If inline rendering fails, stay in that conversation for `run_results` and its available image, and open the same run's `watchUrl` in a browser on the tester machine. Label it **external watch page**. A separately opened interactive host page can mount a new iframe with different pixels. An MCP tunnel alone does not publish the watch URL. If the service is stopped, show the saved screenshot and result labeled **recorded**, or explicitly report missing evidence.

![Live diagnosis from a Playwright run: opener passed and the label is still checking, with d6 expected and d20 observed](../onboarding/images/dice-live-mismatch.png)

*Earlier viewer layout, cropped during a real run before timeout. “Checking” is a live observation, not a terminal verdict. The frozen viewer places these checks below the screenshot.*

| Driver | When to use it | Evidence to retain |
| --- | --- | --- |
| Playwright | First rehearsal or repeatable regression. Request `driver="playwright"` explicitly. | Driver action, changed visible text and screenshot from the assigned tab. |
| API Computer Use | Model-directed screen input. Set `OPENAI_API_KEY` and a supported `PD_COMPUTER_MODEL` on the **tester service**, then use `driver="gpt-computer-use"`. This can incur provider charges. | Actual actor, provider action receipt, same-run result and screenshot. A blocked or empty actor list is not a pass. |
| Built-in desktop Computer Use | The creator asks for native desktop control. Start the tester with `PD_HEADED=1`; use the desktop tool on the assigned Chrome window. Keep the same run and do not start a second driver. | Native action trace and browser witness. External input can leave the service's driver status at ready. [Desktop witness instructions](../onboarding/computer-use.md) |

## What a recorded failure looks like

Suppose your plugin offers a six-sided die. A customer selects **d6** and presses **Roll**. Your server can correctly return six sides while your widget displays “on a d20.” The tester checks what changed on screen and lets you compare it with the actual tool call and reply.

| Healthy widget | Deliberately broken widget |
| --- | --- |
| ![Healthy dice panel with d6 selected and the result 6 on a d6](../examples/openai-dice/evidence/openai-dice-panel.png) | ![Broken dice panel with d6 selected but the result 5 on a d20](../examples/openai-dice/evidence/openai-dice-broken-panel.png) |

*Two recorded browser runs against OpenAI's Call Server Tool example. Both widgets asked the server for six sides. Only the broken copy hard-codes the displayed die type; each roll's number is random.* [Tool and screen evidence](../examples/openai-dice/evidence/proof.json) · [One-line change](../examples/openai-dice/wrong-die-label.patch)

![Two Run viewer cards: the opener passed, the d6 label check failed, and the recorded observation says the result showed d20](../onboarding/images/dice-diagnosis-evidence.png)

*From the frozen recording build: beneath the runner screenshot, the diagnosis card shows which check failed and the evidence card records what happened after the click. This crop omits the private run identifier. It documents the rendered viewer component; a native ChatGPT test needs its own evidence.*

## Diagnose the first missed check

The screenshot above the viewer cards is live until the run finishes. Compare the recorded failure frame with the tool receipt and the plan. For the dice case, the [paired tester receipt](../tester/evidence/openai-dice-pair.json) includes the successful roll response, the wrong visible text and the suggested repair.

- **Find the evidence:** `run_results` returns `lastSuccessful`, `firstFailed`, `comparison`, `failureReport`, `evidence` and `timelineUrl`. The artifacts directory contains `result.json`, `timeline.json` and `step-*.png`. The target and host logs for each dice variant, plus `tester.log` and `outer.log`, are in `runs/creator-demo/`. Keep raw logs and the CDP address in `observer.json` local.
- **Attribute the failure:** Look for `tool.call` and `tool.result` with matching `callSeq`, tool name and caller. In dice, the assistant opens `call_server_tool({})`; the widget sends `call_server_tool__roll_dice({"sides":6})`. Inspect the reply's `sides` and `rolled`, the observed label, and the screenshot. A successful tool result and a visible mismatch localize this failure to the display. Render the suffix from `result.sides`, then rerun in a fresh session.
- **Handle earlier failures:** A 401 on initialize points to test auth; missing opener/invalid arguments point to discovery or the schema. A missing HTML resource points to registration. A host turn that never calls the opener points to the responding model's auth, instructions or availability. A missing button can be a stale plan selector or uninitialized widget. Report the first unsupported or failed step, request and evidence; mark the suspected fix as a hypothesis until a corrected rerun passes.
- **Cleanup:** After inspection, call `close_run` or `curl -fsS -X DELETE "$tester/runs/$id"` for each finished run, then stop only the terminals started for this rehearsal. The multi-service block stops its own child PIDs when interrupted. Artifacts and target data remain on disk for review. Remove only the disposable test state when finished.

For a quick local inventory after the paired run, this prints each verdict, actor and saved screenshot URL. For a selected run, open the corresponding `step-*.png` beside its `result.json`.

```bash
for report in runs/creator-demo/artifacts/*/result.json; do
  jq '{scenario,status,actors,firstFailed,observed:.comparison.observed,
       screenshots:[.evidence[] | {label,url}]}' "$report"
done
```

## Verification and project history

The [verification record](../onboarding/creator-verification.md) lists exactly which commands and outcomes were checked from a fresh public clone and what still needs a native test. [Bundled agent skill](../tester/plugin-diagnoser-plugin/skills/creator-onboarding/SKILL.md)

Plugin Diagnoser began at the **December 2026 Built for ChatGPT hackathon** while debugging Tasting Loops: a saved ranking and a visible next board needed separate evidence. The demo uses OpenAI's MIT-licensed **Call Server Tool** example with an isolated, intentionally faulty copy. [Original project brief](../discussions/03-what-we-need-to-build.md) · [Tasting Loops journey](../tester/evidence/naming.json) · [Dice source and license](../examples/openai-dice/README.md)
