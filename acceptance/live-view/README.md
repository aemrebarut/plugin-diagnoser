# Outer live viewer acceptance

The viewer passed independent delivery review on tester revision `c8f66c1`, using the handoff host from `981531f`. Each case started its own loopback host, tester service and MCP server, with one customer run. The review used the public MCP Python SDK 2.3.0 and headless Chrome. The [receipt](receipt.json) records the two run IDs, resource and screenshot hashes, driver actions and observed service writes.

| Handoff | Customer run | What the viewer showed |
| --- | --- | --- |
| Healthy | `4303b9f2fdf10075ba7f9fa26a788ebc` | The driver sent the run's nonce once. The viewer showed `passed` and the runner's recorded `step-02.png`. |
| Transcript deliberately hidden before Send | `ed5f1fa79065f0ebfb2368e3786a8fb8` | The driver sent its nonce, then timed out waiting to see it. The viewer showed `failed`, the actual failure report and its `step-01.png`. |

In the original review the SDK discovered a viewer attachment on both `create_run` and `run_results`. The current regression requires `open_viewer` to be the only tool that renders a card. Creating a run and reading its status therefore leave the existing viewer in place. Chrome mounted the exact HTML returned by `resources/read`. A separate browser connection captured the customer page before and after typing the nonce. The viewer PNG matched the independent screenshot byte for byte at both points in both runs. The two terminal PNGs also matched their respective evidence files. Screenshots of the visible image element accounted for browser scaling, with mean RGB error at most 1.227 on a 0–255 scale.

Clicking and typing inside the viewer left the customer composer and transcript unchanged. Its only tool calls were serial reads for the selected run. An injected HTTP 503 produced a real MCP error, cleared the displayed image and recovered on the next read. A delayed live reply arrived after each terminal notification. The viewer kept its terminal status, displayed the recorded frame and made no further reads during the 2.6-second observation window. The same terminal check caught stale live pixels on `59c3450` while evidence was loading.

## Reproduce

Run from the review worktree with Google Chrome and `uv` installed. Point `--tester-dir` at the checkout under review.

```sh
uv run --python 3.13 --script acceptance/live-view/probe.py \
  --tester-dir ../build-tester/tester --receipt /tmp/live-view-receipt.json
```

The command runs both cases. Use `--case healthy` or `--case hidden-transcript` for a single case. The probe exits nonzero on an assertion failure, prints the receipt on success and removes its temporary services and artifacts. In a checkout containing the integrated viewer, `--tester-dir` defaults to that checkout's `tester/`.

The review covers the local viewer attachment and the deterministic Playwright handoff. A minimal MCP Apps host supplies the browser handshake. Native ChatGPT rendering, switching one mounted viewer between two customer runs, and paid provider execution were outside this independent check.
