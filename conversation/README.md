# Responding assistant

The browser host constructs one `conversation.agent.Session()` per run. It awaits `session(history, tools, call_tool, emit)` for each customer message or widget follow-up, keeps the instance across browser remounts, and awaits `session.aclose()` when disposing the run. The callable returns the assistant’s final text. The host retains widget-only metadata in its callback and owns browser publication.

Each session owns one authenticated Codex app-server over stdio. It starts one ephemeral parent thread and addresses that exact ID for every turn. Each call sends just the newest user or widget message. Earlier MCP results stay in Codex's real thread context. A repeated successful delivery returns its cached reply. Provider thread or turn ID mismatches close the session. A lost process cannot be silently replaced with a fresh thread. Restarting the host ends its in-memory runs. The original `respond(history, tools, call_tool, emit)` remains available for standalone, single-turn clients.

## Launch and verification

Use Python 3.11+ and an authenticated local Codex CLI. The adapter has no additional Python dependencies or listening HTTP port. The verified CLI is 0.175.0. It supports disabling built-in agents while keeping the code-mode router required for MCP calls. If multiple versions are on PATH, the adapter selects the first CLI at least that recent. To select the same installation used in the sprint:

```sh
export PD_CODEX_BIN="$HOME/.local/bin/codex"
"$PD_CODEX_BIN" login status
python3 -m conversation.proof
python3 -m conversation.session_proof
python3 -m unittest conversation.test_agent
```

Run `codex login` under the host's OS user if a login is needed. `PD_CODEX_MODEL` optionally selects a model available to that CLI login. Start the host with the disposable scenario and its bearer in the **host** environment. The fixture proof requires no bearer. It succeeds only when a real model calls the in-memory target once and includes a newly generated receipt from that call in its reply.

## Tool and target isolation

A run has a private temporary directory and Unix socket. Before creating a model thread the adapter reads the operating user's MCP server registrations, explicitly disables each one in its own process, and verifies that the effective enabled set contains only its disposable server. It disables connected apps, plugins, native agents, hooks, shell and browser tools and web search. Model command permissions limit filesystem reads to the temporary working directory and disable network access. The CLI retains network access for authenticated inference. Worker processes receive one assignment, ignore user config and have no target MCP server. The host must bind the callback to a disposable target and keep credentials in the host process.

`assistant.mcp.initialize` and `assistant.mcp.tools_list` record actual bridge discovery. Each `assistant.provider.turn_started` and `assistant.provider.turn_completed` records the confirmed provider thread and turn IDs. `assistant.tool.requested` and `assistant.tool.completed` correlate a model request with the host callback result. Separate target receipts and browser events establish a backend state change or visible board. When a Tasting Loops receipt explicitly requests a refill and the model finishes early, `assistant.continuation.missing` identifies the last receipt and next expected tool. It does not trigger a substitute call.

`python3 -m conversation.session_proof` runs two concurrent, independent parents. Each model sees a unique receipt in its first tool result. That receipt is absent from its chat history and final reply. On its second turn, the model must present that receipt and the new panel ticket to the correct target. The proof checks the provider thread IDs, four distinct turn IDs across the two parents, and actual target arguments.

## Tasting Loops Work plans

After the model claims `taste.batch` or `taste.feedBatch`, it can request `delegate_assignments`. Each writer gets the claim's brief and its own instructions. Each judge receives the brief, its own rubric and the actual candidate names in the order specified by that rubric. The parent must explicitly submit the exact completed arguments for that claim. The adapter blocks a missing, altered or failed delegation before the target callback. Target calls receive no automatic retry. A rate-limited worker can retry twice; retry and phase events identify its claimed batch, role and outcome.

The host entry point uses Codex by default. Another backend can implement `complete(history, tools, call, instructions, observe)` and `assignment(task, json_schema)` and pass them to `conversation.agent.run_turn`. Complete returns the final text; assignment returns the worker's JSON as text. Both functions are asynchronous.

The browser driver, native ChatGPT validation and the outer tester plugin are separate from this adapter.

## Verified on the disposable target

On December 10, 2026, Playwright drove the integrated host at revision `f8ed506` in run `9caaad66a65e7a43589a66643771ef34`. Its real Continue button sent a panel message at event 40. That message entered chat at 41 and the assistant claimed the batch at 51. The target accepted the first batch, one widget rank and a feed submission (target receipts 2528, 2531 and 2622). Both submissions ran on provider thread `01a261ec-e78f-70f1-887b-4dec5b0c1c4e`, turn `01a261ed-016a-72f3-a9c1-99832ef06772`. A different round appeared without manual retry. Two of its three display names repeated.

An independent Chrome remount probe reloaded run `6da9c91787ec091f79ca6d4d2d9f2d7e` between the composer and the real panel's follow-up. Both provider turns used thread `01a261ec-cadd-75c0-af92-1411c49e59fd`; the next board rendered. Disposal returned HTTP 204, the watch URL then returned 404, the parent process exited, and its temporary directory and socket disappeared. These checks cover the local host and real responding model. Native ChatGPT panel behavior, the outer plugin invocation and GPT Computer Use require independent evidence.
