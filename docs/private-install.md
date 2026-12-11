# Install Plugin Diagnoser in a private ChatGPT workspace

A creator describes a journey. The tester opens a disposable browser, operates the customer interface with the selected driver, and reports what appeared on screen. The plugin ZIP contains the outer MCP launcher, its connection manifests and two skills. The demo machine also needs a Plugin Diagnoser checkout for the host and browser service, Python 3.12, uv, and Google Chrome.

For a creator's own plugin, give a **local coding agent** the repository or disposable MCP URL and the expected visible journey. The agent prepares the target, discovers its opener and widget, and registers the browser checks. Once the target is connected, the installed private plugin can register additional journeys and run them in the same chat. After updating an existing connection, refresh its tools and start a new chat. Confirm that the tool list includes `register_journey` before trying a new interaction. To rehearse a real widget, use the complete healthy and broken dice walkthrough. [Creator and agent guide](agent-setup.md)

## 1. Start a one-message demo

From the **repository root**, run each command in its own terminal. Keep all three running. These ports must be free; use a separate demo environment if they are already serving someone else.

```sh
# Terminal 1 · disposable chat page; no target credentials or model needed
uv run --python 3.12 --with-requirements host/requirements.txt python -m host --handoff-only --port 8876
```

```sh
# Terminal 2 · browser driver and read-only watch page
uv run --python 3.12 --with-requirements tester/requirements.txt python tester/service.py --host-url http://127.0.0.1:8876 --port 8878
```

```sh
# Terminal 3 · the outer MCP server to connect to ChatGPT
uv run --python 3.12 --script tester/plugin-diagnoser-plugin/server.py --http-port 8879
```

The packed `server.py` can replace the script path in terminal 3. Both manifests point to `http://127.0.0.1:8879/mcp` for same-machine clients. The service listens on port 8878 and keeps evidence under `runs/tester/<runId>/`.

## 2. Connect in private ChatGPT and install the skills

1. In Platform tunnel settings, select or create a dedicated Secure MCP Tunnel associated with the intended ChatGPT workspace. On the demo machine, use the official `tunnel-client` quickstart to configure an **HTTP MCP** profile named `plugin-diagnoser-plugin`. Use the actual tunnel ID and set `--mcp-server-url http://127.0.0.1:8879/mcp`. Supply the restricted runtime key via the client environment. Port 8879 is the tester MCP endpoint; keep the browser service, CDP port, host and target credentials private. [Secure MCP Tunnel setup](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
2. Run `tunnel-client doctor --profile plugin-diagnoser-plugin --explain`, then leave `tunnel-client run --profile plugin-diagnoser-plugin` running. In ChatGPT web, open **Plugins → + → Add custom MCP server**, name it **Plugin Diagnoser**, choose **Tunnel** and select that same tunnel. The shipped loopback server has no separate application login, so select **No authentication** for that private connection if your workspace permits it. Create the private plugin, install it, refresh its tools, and select it with `@` in a fresh chat. The loopback URL in the ZIP is for the machine running the server; no public URL or app ID is needed here. [Custom MCP connection](https://developers.openai.com/api/docs/guides/custom-mcp-server)
3. For personal use, extract the ZIP locally. Under **Plugins → Skills → Add → Upload from your computer**, install each workflow from its own `skills/<name>/SKILL.md`: **creator-onboarding** and **test-with-computer-use**. Confirm both under Installed. If your workspace attaches skills to the private plugin instead, its authorized editor can add those same two skills to the existing plugin. Connecting the MCP server alone discovers tools; skill installation is a separate check. [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) · [Editing a private plugin](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt)

For **local Codex** instead, use the checkout's marketplace. Run `codex plugin marketplace add "$PWD/tester"`, then `codex plugin add plugin-diagnoser-plugin@plugin-diagnoser-local`. Start a new session. That source includes both skills and uses the same-machine MCP connection.

## 3. Show one run

> Use Plugin Diagnoser to create a handoff run, immediately open its Run viewer here, drive it with Playwright, and show the result. Tell me the unique phrase and the run ID.

| Model-facing tool | Demo action |
| --- | --- |
| `register_journey(target, plan)` | Register a new test on a connected target. Omit the plan to inspect its template. |
| `create_run(request, scenario="handoff")` | Save the returned run ID, nonce and watch URL. |
| `open_viewer(run_id)` | Call in the original conversation immediately after creation. Follow the checks, expected/observed text and runner image for this run while the driver works. |
| `drive_run(run_id, driver="playwright")` | Explicitly select Playwright for this first demo. |
| `run_results(run_id)` | Poll until terminal. Match the actor, phrase and visible transcript to the same run. |
| `close_run(run_id)` | Release the browser after inspecting the result. The local evidence remains. |

Open the returned watch URL **on the demo machine**. The MCP tunnel carries tool calls and registered resources; it does not make loopback web links reachable from another device. Builds that include `live-view.html` can advertise the tester's read-only outer viewer. Verify it in the installed ChatGPT conversation before saying it rendered there. The tested creator's interactive widget stays in the external mock.

**For the Tasting Loops demo**, use the bundled **creator-onboarding** skill to launch an isolated Work endpoint and obtain its scenario and `target.env`. Start terminal 1 in a fresh shell with that environment sourced, an authenticated Codex CLI, and the scenario host instead of `--handoff-only`:

```sh
uv run --python 3.12 --with-requirements host/requirements.txt --with-requirements onboarding/requirements.txt \
  python -m host --port 8876 --scenario "$demo/scenario.json"
```

Here `demo` is the directory printed by the isolated launcher. In a fresh run ask: “Test Tasting Loops. Name this plugin, rank the first three, save, and show me the next three. Use Playwright.” Require the first visible names, one accepted rank, and three different visible names in the same target session. If it fails, show the first missed check and its screenshot. For model-driven input, use **test-with-computer-use** and identify whether desktop Computer Use or the API driver acted. Stop the demo processes and tunnel client when finished.
