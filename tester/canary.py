"""Explicit Playwright control fallback for the reviewer's disposable nonce fixture."""

import argparse
import json

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cdp")
    parser.add_argument("url")
    parser.add_argument("nonce")
    args = parser.parse_args()
    with sync_playwright() as engine:
        browser = engine.chromium.connect_over_cdp(args.cdp)
        (page,) = [
            page
            for ctx in browser.contexts
            for page in ctx.pages
            if page.url == args.url
        ]
        page.get_by_label("Test phrase").fill(args.nonce)
        page.get_by_role("button", name="Submit").click()
        print(
            json.dumps(
                {
                    "driver": "playwright",
                    "target": page.url,
                    "typed": args.nonce,
                    "observed": page.locator("#observed").inner_text(),
                }
            )
        )


if __name__ == "__main__":
    main()
