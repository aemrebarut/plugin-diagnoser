# Browser host

The host serves a conversation, the connected plugin's own panel, and a live event timeline. Each run has its own transcript, queue of assistant turns, MCP connection, resource cache, and ordered events. The driver types into the composer. Opening a run or viewing its URL does not submit the creator's test request as a customer message.

## Start the host

From the integrated repository, start the disposable target using the onboarding instructions. Source its generated `target.env` in the **host process**. Use a host account with the conversation lane's authenticated Codex CLI.

```sh
uv venv --python 3.13
uv pip install -r host/requirements.txt -r onboarding/requirements.txt
.venv/bin/python -m host --port 8876 --scenario /path/to/scenario.json
```

The scenario name is the file's `name` property or its filename stem. Each run creates a new `Target.from_file(path)` and discovers its tools. A setup or discovery failure is visible on that run's timeline. The assistant decides when to call the opener. Only a successful tool result referencing an advertised UI resource mounts a panel.

```sh
curl --json '{"scenario":"tasting-loops","request":"Name this plugin, save a ranking and show the next three."}' \
  http://127.0.0.1:8876/runs
```

Open the returned `url` to interact. For a shared view of the actual customer's browser, use the tester service's watch URL. Another visit to the host page mounts another interactive copy of the widget. The tester owns fresh browser contexts, screenshots and the read-only viewer. The host binds to loopback.

For the browser handoff probe alone, use `python -m host --handoff-only` and scenario `handoff`. This records composer input with no target or responding assistant. The status badge identifies this mode explicitly. For separate worktrees use `PYTHONPATH` to point at the conversation and onboarding roots and `--stylesheet /path/to/host/static/mock.css` to preview the UI lane's stylesheet.

## HTTP and timeline

| Entry point | Behavior |
| --- | --- |
| `POST /runs` | JSON object with `scenario` and `request`. Returns HTTP 201 with `runId`, `url` and initial `state`. |
| `GET /runs/{id}` | Interactive chat and panel. Playwright selectors are `[data-testid="composer"]`, `[data-testid="send"]` and `iframe[data-testid="widget"]`. |
| `GET /runs/{id}/events` | Full append-only JSON array ordered by one-based `seq`. Every event has `runId`, UTC `at`, `kind` and `data`. |
| `DELETE /runs/{id}` | Cancel the pending assistant turn, close the target connection and discard host state. Onboarding owns disposal of the target database. |

A panel's `ui/message` receives a receipt after the host accepts its text blocks into the same run's user conversation. `chat.message` preserves role, source and content. `bridge.request` and `bridge.ack` link via `requestSeq`. `tool.call` records the `assistant` or `widget` caller, name and arguments. `tool.result` links via `callSeq` and includes the MCP result and error flag. `widget.published` identifies the resource. `widget.ready` records the iframe's initialized notification. `widget.notified` records the browser posting tool input and result to the iframe. Check the actual widget DOM or screenshot for a visible outcome.

The host serves retrieved resource HTML in an opaque-origin iframe with scripts enabled. The bridge checks the sending window and origin, negotiates MCP Apps initialization, restricts calls using tool visibility, delivers tool input/results and supports active-conversation text messages. Unsupported methods return JSON-RPC errors and produce timeline events. The sandbox supports self-contained HTML and per-widget declared external scripts, styles, images, and API origins. The browser enforces the widget’s content security policy and the destination’s CORS policy. See the [Chromium acceptance checks](../acceptance/compat/README.md) for the tested cases. Widget state is a standalone prototype.

The registry and history live in memory until disposal or shutdown. Use a disposable target or a test account. Host disposal does not undo writes to a target database. A native ChatGPT tool call, remote reachability and driver identity require separate tester evidence.
