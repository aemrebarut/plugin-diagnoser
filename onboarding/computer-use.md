# Verify Computer Use before testing the plugin

Run this one-message check on a disposable mock. It produces evidence about browser control without invoking the target plugin or needing a working naming model. There are two separate drivers. The API route uses an OpenAI API project. The desktop route uses Computer Use in the operator's ChatGPT app.

## Prepare a host and tester

From the repository root, start a handoff-only host in one terminal:

```sh
uv run --python 3.12 --with-requirements host/requirements.txt python -m host --handoff-only --port 8890
```

In a second terminal, pick **one** mode before starting the tester.

- **API driver:** Load an authorized `OPENAI_API_KEY` from your server-side environment or private environment file. Set `export PD_COMPUTER_MODEL=gpt-6.2-sol` if the project has access to that model. This was the model used in our verified API check. Leave `PD_HEADED` unset. The API receives screenshots from the disposable tab. Keep keys out of the mock, chat, scenario files and evidence. [API Computer Use](https://developers.openai.com/api/docs/guides/tools-computer-use)
- **ChatGPT built-in:** Set `export PD_HEADED=1` so the assigned Google Chrome tab is visible. This route needs a Computer Use-enabled ChatGPT desktop app on the same computer. In Work or Codex, open **Settings → Computer use** and enable the appropriate control for Chrome. On macOS, follow the app's prompts for Screen Recording, Accessibility, and permission to control Chrome. This route needs no API key. [ChatGPT Computer Use setup](https://learn.chatgpt.com/docs/computer-use)

Install Google Chrome on the tester machine. Then launch the tester from that same second terminal:

```sh
uv run --python 3.12 --with-requirements tester/requirements.txt python tester/service.py \
  --host-url http://127.0.0.1:8890 --port 8891 --artifacts runs/cu-check --timeout 75
```

## Create a run and attach a witness

Use a third terminal in the same checkout. These examples use `curl`, `jq` and `uv`.

```sh
tester=http://127.0.0.1:8891
run=$(curl -fsS "$tester/runs" -H 'Content-Type: application/json' \
  -d '{"scenario":"handoff","request":"Computer Use check"}')
id=$(printf '%s' "$run" | jq -er .runId)
phrase=$(printf '%s' "$run" | jq -er .nonce)
watch=$(printf '%s' "$run" | jq -er .watchUrl)
dir="runs/cu-check/$id"
printf 'Run: %s\nPhrase: %s\nViewer: %s\n' "$id" "$phrase" "$watch"
uv run --python 3.12 --script acceptance/control/observe.py \
  --cdp "$(jq -er .cdp "$dir/observer.json")" --target "$(jq -er .url "$dir/observer.json")" \
  --watch "$watch" --run-id "$id" --nonce "$phrase" --surface host \
  --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' \
  --timeout 600 --output "$dir/witness" > "$dir/witness.log" 2>&1 &
```

The executable path above is for macOS. On other platforms supply the installed Chrome executable. Wait for `READY` in `$dir/witness.log`. The witness has found the assigned tab and matched its blank frame with a separately opened read-only viewer. The watch link displays the run. Input goes into the assigned mock tab.

## Run the chosen driver

**API:** In the third terminal, start exactly one driver and check its result:

```sh
curl -fsS "$tester/runs/$id/drive" -H 'Content-Type: application/json' \
  -d '{"driver":"gpt-computer-use"}' | jq '{status,detail}'
curl -fsS "$tester/runs/$id" | jq '{status,actors,passed,detail}'
```

Poll the second command until terminal. Require `passed`, `actors: ["gpt-computer-use"]`, a provider response/call ID on the input action in `$dir/timeline.json`, and a matching composer event and viewer capture in `$dir/witness/observer.json`. A blocked result with no actors means no model input occurred. Check the **tester process's** two environment variables if the driver reports missing configuration.

**ChatGPT built-in:** The tester opened a separate Chrome instance with a temporary profile. Select that existing window (on macOS use Mission Control if the normal Chrome tab picker only shows your personal profile). The tab title includes the first eight run-ID characters on current hosts. Confirm the exact `/runs/<id>` path. A `/watch/<id>` page is read-only. Keep the assigned tab open. In a Computer Use-enabled ChatGPT desktop chat, paste this prompt, replacing the bracketed phrase with the actual phrase printed above:

> Use built-in Computer Use to operate the already-open Google Chrome tab for Plugin Diagnoser labeled “Computer Use check.” Type [exact phrase] into its message box and click Send once.

Let ChatGPT perform the typing. Retain ChatGPT's action trace showing it controlled Chrome. Pair that trace with the witness's matching target and viewer screenshots, composer event and run ID. The host event alone cannot identify whether a human or ChatGPT typed. This external-control probe does not call `drive_run`; its tester status can remain `ready`. Use the witness and native action trace for the verdict. If the tab isn't found, compare its address with `url` in the local observer file; opening a new tab creates a different browser target.

If ChatGPT can only search the regular Chrome profile, give it the interactive URL from `jq -r .url "$dir/observer.json"`. On the same machine it can open that URL in its accessible Chrome and complete the host-backed check. Match the native action trace to the run's composer event. Request a screenshot directly from native Computer Use when you need visual evidence from that tab. The existing watch page continues to capture the disposable tab. For Playwright itself to operate a regular Chrome tab, Microsoft offers a separately installed [Playwright extension](https://github.com/microsoft/playwright/blob/main/packages/extension/README.md); the tester's current Python driver uses its own profile.

Once verified, repeat the desired customer journey on a host configured for the creator's real plugin. Stop the disposable services when finished.
