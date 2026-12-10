# Browser control checkpoint

**Gate result: local Playwright handoff passed. Actual GPT Computer Use and the native ChatGPT request remain unverified.** The first checkpoint went to the coordinator at 21:25 UTC on December 10, 2026. At 21:28 UTC the independent observer confirmed the first same-run viewer match. All runs below used disposable Chromium targets on loopback.

| Entry point and run | What the customer browser did | Independent evidence |
| --- | --- | --- |
| Reviewer fixture, `control-3d9c8f29da30` | The tester's Playwright process submitted `nonce-d715fb1963db00016d8c`. The fixture keeps its state in that tab. Opening another copy starts empty. | [Actor](evidence/actor.json) · [Observer](evidence/observer.json) · [Viewer](evidence/after-watch.png) |
| Direct HTTP creation on the isolated Tasting Loops host at port 8877, `d7e84a7acc276605a179e7dc653168cf` | A separate Playwright actor entered `host-nonce-79d4d822bd4b68ad`. Host event 3 recorded the exact text as a customer message from the composer. | [Actor](evidence/host/actor.json) · [Observer and host event](evidence/host/observer.json) · [Viewer](evidence/host/after-watch.png) |
| Local stdio MCP client calling the tester plugin on a handoff-only host, `4f405d901a77586906f886b9c07fbf92` | `create_run` returned the watch URL and nonce. `drive_run(gpt-computer-use)` returned `blocked` and no actors. A separate, explicit `drive_run(playwright)` sent `pd-eeb5670ac9e30730f72a3d94`. `run_results` returned `passed` with the sole actor `playwright`. Host event 2 recorded the nonce. | [Four MCP calls and responses](evidence/mcp/calls.json) · [Observer and host event](evidence/mcp/observer.json) · [Viewer](evidence/mcp/after-watch.png) |

The observer attached over the Chrome DevTools Protocol (CDP) to the one existing tab with the assigned URL. It sampled an empty baseline before the actor received the go-ahead. It then required the exact nonce in a visible submitted message. A separate browser opened the read-only watch page. All 1200 × 800 target pixels matched the rendered watch frame, both before and after the action, on each run. The before and after hashes differ. The recorded target ID identifies the browser tab; the actor receipts identify who supplied the input.

**Deliberately broken viewer:** On the MCP run the observer first matched the live frame. In a separate viewer it then intercepted only that viewer's image requests and replayed the pre-input frame. The run ID and composer event still matched. The observer rejected the stale pixels. [Failure receipt](evidence/mcp/negative.json) · [Frozen viewer](evidence/mcp/stale-viewer-mismatch.png)

### Computer Use capability inventory

| Supported surface checked in this session | Observed result |
| --- | --- |
| Native Computer Use in the tool registry | No native computer action was listed. The installed unified-computer-use bundle declared `cua_repl`. A live MCP lookup returned `unknown MCP server 'cua_repl'`; the local server configuration marked it disabled. |
| Computer Use through Node REPL | The installed Mac Computer Use guide documents `@oai/sky`. Its documented import succeeded. Its first read-only discovery call, `sky.list_apps()`, returned **`Trusted RPC service is not configured: sky`**. No app received a native input action. |
| Node REPL browser capabilities | The active tool description advertises the in-app Browser and Chrome through their respective plugins. Neither skill was listed for this session. Their installed guides require a listed browser skill. The configured REPL trusted service was browser-only. The headless tester target had a CDP endpoint for Playwright. |
| Tester service's GPT Computer Use driver | The actual MCP call returned **`Configure OPENAI_API_KEY and PD_COMPUTER_MODEL in the tester service`** with zero actors. The observer saw input only after the explicit fallback call. |
| Native outer plugin and creator-side viewer | The stdio MCP call originated from a local client. No ChatGPT UI was automated, and no native tester call or off-machine viewer was witnessed. The screenshots and receipts establish local reachability only. |

**Next gate:** Repeat the nonce check with a supported Computer Use service bound to the same disposable browser, then request the run from the tester in native ChatGPT. A desktop Computer Use service needs an allowed, headed test browser. The naming journey, panel outcomes and remote network path are separate checks. These probes made no changes to live Tasting Loops.

### Recheck the saved screenshots

From the repository root, run `uv run acceptance/control/verify_evidence.py`. It reads the archived PNGs, extracts the complete target frame from each watch screenshot, and compares the RGB bytes and recorded SHA-256 digest. It also checks the host composer receipts against the observed text. Loopback links in the receipts identify the original runs and may have expired.

### Repeat the live fixture check

Use an integrated checkout containing both `tester/` and `acceptance/control/`, plus a test Chrome installation for the tester service. Generate a fresh run ID and nonce. Use the same values across terminals. `TARGET` identifies the test tab and `WATCH` identifies the viewer.

```sh
RUN_ID="control-$(python3 -c 'import secrets; print(secrets.token_hex(6))')"
NONCE="nonce-$(python3 -c 'import secrets; print(secrets.token_hex(10))')"
TARGET="http://127.0.0.1:18875/runs/$RUN_ID"
WATCH="http://127.0.0.1:18876/watch/$RUN_ID"
```

1. Start the fixture with `python3 acceptance/control/fixture.py --run-id "$RUN_ID" --port 18875`.
2. In another terminal, run `uv run --with-requirements tester/requirements.txt python -u tester/service.py --port 18876 --canary-url "$TARGET"`. Set `CDP` to the loopback CDP URL it prints for this run.
3. Start the read-only observer with the command below. Use Playwright's installed Chromium or pass `--browser-executable` pointing to a test browser. Wait for `READY`. A target URL that opens in a different browser cannot satisfy this check.

```sh
uv run acceptance/control/observe.py \
  --cdp "$CDP" --target "$TARGET" --watch "$WATCH" \
  --run-id "$RUN_ID" --nonce "$NONCE" --output "/tmp/$RUN_ID"
```

4. On a supported Computer Use connection to the assigned target, type the nonce in **Test phrase** and press **Submit**. Save the Computer Use action receipt separately. For an explicitly Playwright-only run, use `uv run --with playwright python tester/canary.py "$CDP" "$TARGET" "$NONCE"` and retain its actor receipt.
5. The observer exits nonzero on mismatch or timeout. A successful run writes the receipt and before/after screenshots to the output directory. Use `--surface host` with an actual host run to check the customer transcript and same-run composer event as well.
