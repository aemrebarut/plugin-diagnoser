# Chromium pane compatibility acceptance

These probes exercise synthetic widgets through Plugin Diagnoser. The network probe runs the selected checkout's host, onboarding adapter, responding Codex session and tester Chromium profile. It sends requests through the customer composer, waits for the model to open each widget over MCP, and observes the registered iframe. The state probe exercises the separate in-memory prototype served from the extensions checkout.

## Reproduce

Use an authenticated Codex CLI compatible with the host, an installed Google Chrome, and `uv`. Run the following from the repository containing this acceptance directory. Set the two paths to the checkouts under test. Once the lanes are integrated, both paths can be the repository root.

```sh
uv run --script acceptance/compat/probe.py --checkout ../build-assets
uv run --script acceptance/compat/state.py --checkout ../build-extensions
```

Each command starts and stops its own loopback services and fresh browser profile. It prints the directory containing `proof.json` and screenshots, and exits nonzero on a failed check. Pass `--out NEW_DIRECTORY` to choose the output path. The default network driver calls the checkout's actual `tester.browser.Browser.attach`. Use `--direct` to run the host with a plain Chromium context and isolate the effect of the tester's request filter. The navigation check applies to the attached profile.

## Network evidence

| Checkout and driver | Observed result |
| --- | --- |
| Baseline `67f3a33`, plain Chromium | **First red.** Widget A received its opening tool result. Its declared script, stylesheet, image and API were blocked by the iframe CSP. The origin servers received zero requests. [Receipt](evidence/host-red.json) · [Widget A](evidence/host-red-a.png) |
| Host policy `8074eae`, plain Chromium | **First host green.** A executed the external bundle, loaded the image and stylesheet, and displayed the fresh API value. The missing-CORS response reached Chromium but stayed unreadable. B's restricted policy and C's inline button both worked. [Receipt](evidence/host-green.json) |
| Same `8074eae`, tester-attached Chromium | **Tester red.** A's response CSP included its declared origins, but the tester filter prevented all five asset/API requests from reaching their servers. The self-contained C still worked. [Receipt](evidence/tester-red.json) |
| Tester routing `eb90b8e`, tester-attached Chromium | **Integrated green.** The origin servers saw five browser GETs and one rejected OPTIONS. B produced zero server hits, C remained clickable, and top-level navigation to A’s declared origin was rejected. The synthetic bearer did not appear in the browser traffic inspected. [Receipt](evidence/attached/proof.json) · [A](evidence/attached/a.png) · [B](evidence/attached/b.png) · [C](evidence/attached/c.png) |

The first three runs predate the custom-header preflight case. To reproduce the baseline failure, point `--checkout` at a checkout of `67f3a33` and run with `--direct`. To reproduce the tester failure, select `8074eae` and omit `--direct`.

Widget A's MCP `resources/read` result carries exact loopback origins in the matching HTML item's `_meta.ui.csp.resourceDomains` and `connectDomains`. A and B request the same origins under different paths, so the independent HTTP receipts identify the requesting widget. All responses disable caching.

| Check | What the final attached probe measures |
| --- | --- |
| Declared resources | A's external script changes visible text, its decoded image measures 7 × 5 pixels, and its external CSS gives the swatch the expected computed color. Each origin URL appears in Chromium's requests and the origin server's receipt. |
| Successful API read | The server generates a fresh fruit value for the run. A displays the exact value it read from the declared API. |
| Missing CORS | A second declared API returns HTTP 200 without an allow-origin header. The server receives the opaque iframe's `Origin: null`. Chromium reports CORS, and the widget displays “unreadable.” |
| Rejected preflight | A GET with the `X-Fixture-Probe` header prompts a real OPTIONS request at the declared API. The origin records the requested header and method, returns 403, and receives no subsequent GET. |
| Undeclared origin and policy isolation | Chromium emits a `connect-src` violation for A's undeclared fetch. B opens in the same host run with its own resource URI and no declarations. Its external script, stylesheet, image and API attempts produce policy violations. Neither the undeclared origin nor any B path receives a request. |
| Self-contained widget | C receives its own MCP tool result, and clicking its inline button changes its visible label. |
| Top-level navigation | The tester reopens A, verifies its external bundle ran, then tries to navigate the assigned top-level page to a benign HTML page on that same declared asset origin. Chromium rejects the navigation. The destination receives zero requests. |
| Browser credentials and direct delivery | The MCP target requires a disposable host-only bearer. The probe checks observed browser request URLs, headers and bodies, and completed response headers and bodies, for that value. It also checks for a browser Authorization header or a request to the MCP endpoint. The asset and API servers receive Chromium requests directly, including the iframe's CORS headers. |

## Widget state

At `63c30ab`, the standalone prototype passed 17 visible checkpoints. The probe saved four distinct values on the same iframe URL across two runs and two widget slots. After an unsaved edit, **Remount widget** detached the old frame, and the replacement showed the last acknowledged selection. Switching away and back restored the right value in all four slots. Reloading the parent cleared each slot. [Receipt](evidence/state/proof.json) · [Remounted selection](evidence/state/remount.png) · [Second run](evidence/state/second-run.png)

**Scope:** The network checks cover the standard resource declaration, a synthetic MCP target, a real responding Codex session and the specified browser path. The missing-CORS and CSP diagnoses come from independent browser and server observations. This probe does not verify a creator-facing diagnosis, the legacy declaration format, an outer ChatGPT journey or a population-wide compatibility rate. The widget-state result applies only to the standalone prototype; native ChatGPT restoration and the integrated host state bridge were not tested.
