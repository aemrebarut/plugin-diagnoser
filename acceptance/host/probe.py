# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.65.3"]
# ///
"""Check a running loopback host through its browser entry point and an independent target log."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from browser import Run
import tasting


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["tasting-loops", "followup"])
    parser.add_argument("--host", required=True)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--timeout", type=float, default=600, help="maximum seconds per checkpoint")
    parser.add_argument("--channel", help="e.g. chrome for installed Google Chrome")
    parser.add_argument("--panel-continue", action="store_true",
                        help="open Tasting Loops, wait and trigger generation with its Continue button")
    parser.add_argument("--retry-refill", action="store_true",
                        help="allow one visible refill-retry click in the panel continuation test")
    opt = parser.parse_args()
    if opt.retry_refill and not opt.panel_continue:
        parser.error("--retry-refill requires --panel-continue")
    if opt.panel_continue and opt.mode != "tasting-loops":
        parser.error("--panel-continue applies to tasting-loops")
    host = urlsplit(opt.host)
    if host.scheme != "http" or host.hostname not in {"localhost", "127.0.0.1"} or host.path not in {"", "/"}:
        parser.error("--host must be a disposable loopback host")
    if not opt.trace.is_file():
        parser.error("--trace must identify the running disposable target's trace file")
    os.umask(0o077)
    output = Path(tempfile.mkdtemp(prefix="pd-host-proof-"))
    print("Evidence directory", output, flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=opt.channel)
        runs = []

        def start(prompt):
            run = Run(browser, opt.host.rstrip("/"), opt.mode, prompt, output, opt.timeout)
            runs.append(run)
            print("Started", run.id, flush=True)
            return run

        try:
            if opt.mode == "tasting-loops":
                prompt = ("Name this plugin and open the panel. I will rank the first three names and "
                          "save my placements there. Then show me the next three.")
                if opt.panel_continue:
                    prompt = ("Open the Tasting Loops panel now. For this first turn call only the panel "
                              "opener, and then wait for me. I want to start generation myself with its "
                              "Continue in ChatGPT button. When you receive the panel message, generate "
                              "the first three names. I will place and save them in the panel. Then show "
                              "me the next three. Follow the plugin's refill instructions.")
                run = start(prompt)
                if opt.panel_continue:
                    tasting.press_continue(run)
                tasting.journey(run, opt.trace, allow_visible_retry=opt.retry_refill)
                run.finish("passed_with_manual_refill" if run.proof.get("manualRefill") else "passed")
            else:
                from followup import pair
                pair(start, opt.trace)
            print(json.dumps([r.proof for r in runs], indent=2))
        except Exception as error:
            for run in runs:
                if run.proof.get("status") not in {"passed", "expected_failure_detected"}:
                    run.proof["error"] = str(error)
                    run.finish("failed")
            print(f"FAIL {error}", file=sys.stderr)
            return 1
        finally:
            browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
