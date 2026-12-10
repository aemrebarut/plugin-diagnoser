# Responding assistant

The browser host imports `conversation.agent.respond(history, tools, call_tool, emit)`. The assistant receives the run's ordered chat, including panel follow-ups, in a fresh Codex turn. Codex discovers the model-visible MCP descriptors, selects a tool, receives its result and continues within the turn. The server never supplies target credentials to Codex. The host keeps widget-only metadata in its callback and owns browser publication.

## Launch and verification

Use Python 3.11+ and an authenticated local Codex CLI. The adapter has no additional Python dependencies or listening HTTP port. The verified CLI is 0.175.0. It supports disabling built-in agents while keeping the code-mode router required for MCP calls. If multiple versions are on PATH, the adapter selects the first CLI at least that recent. To select the same installation used in the sprint:

```sh
export PD_CODEX_BIN="$HOME/.local/bin/codex"
"$PD_CODEX_BIN" login status
python3 -m conversation.proof
python3 -m unittest conversation.test_agent
```

Run `codex login` under the host's OS user if a login is needed. `PD_CODEX_MODEL` optionally selects a model available to that CLI login. Start the host with the disposable scenario and its bearer in the **host** environment. The fixture proof requires no bearer. It succeeds only when a real model calls the in-memory target once and includes a newly generated receipt from that call in its reply.

## Tool and target isolation

Each parent turn uses a private temporary directory and Unix socket. Codex ignores user config, has connected apps, plugins, web search, shell and browser tools disabled, and receives one MCP server built from that run's callbacks. Its model permissions grant read access to the temporary working directory and disable network access for commands. The CLI retains network access for authenticated inference. Worker processes receive a single assignment and no target MCP server. The adapter forwards only model-visible tools and MCP result fields and never opens the target endpoint itself. The host must bind its callback to a disposable target.

`assistant.mcp.initialize` and `assistant.mcp.tools_list` record the actual bridge handshake. `assistant.tool.requested` and `assistant.tool.completed` correlate the model's request with the callback result. The host's separate target receipts and browser events establish whether a tool changed state or a board became visible. Public backend diagnostics contain allowlisted properties and error categories.

## Tasting Loops Work plans

After the model claims `taste.batch` or `taste.feedBatch`, it can request `delegate_assignments`. Each writer gets the claim's brief and its own instructions. Each judge receives the brief, its own rubric and the actual candidate names in the order specified by that rubric. The parent must explicitly submit the exact completed arguments for that claim. The adapter blocks a missing, altered or failed delegation before the target callback. Target calls receive no automatic retry. A rate-limited worker can retry twice; retry and phase events identify its claimed batch, role and outcome.

The host entry point uses Codex by default. Another backend can implement `complete(history, tools, call, instructions, observe)` and `assignment(task, json_schema)` and pass them to `conversation.agent.run_turn`. Complete returns the final text; assignment returns the worker's JSON as text. Both functions are asynchronous.

The browser driver, native ChatGPT validation and the outer tester plugin are separate from this adapter.
