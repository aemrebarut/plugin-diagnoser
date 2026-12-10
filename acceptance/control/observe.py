# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.50,<2", "pillow>=10,<14"]
# ///
"""Read-only witness for a nonce in the fixture or host and a separate viewer."""

import argparse
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from math import ceil, floor
from pathlib import Path
import time
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import expect, sync_playwright


def loopback_url(value):
    parts = urlsplit(value)
    if (parts.scheme != "http" or parts.hostname != "127.0.0.1"
            or parts.username or parts.password or parts.query or parts.fragment):
        raise argparse.ArgumentTypeError("expected a plain http://127.0.0.1 URL")
    return value


def pixels(png):
    with Image.open(BytesIO(png)) as img:
        return img.size, hashlib.sha256(img.convert("RGB").tobytes()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def frame_origin(shown, box, size, digest):
    # Compare the target with the displayed pixels in the full watch capture.
    # Fractional CSS coordinates round to one of the two adjacent pixels.
    with Image.open(BytesIO(shown)) as image:
        width, height = size
        if abs(box["width"] - width) >= 1 or abs(box["height"] - height) >= 1:
            return None
        for x in {floor(box["x"]), ceil(box["x"])}:
            for y in {floor(box["y"]), ceil(box["y"])}:
                if x < 0 or y < 0 or x + width > image.width or y + height > image.height:
                    continue
                crop = image.crop((x, y, x + width, y + height)).convert("RGB")
                if hashlib.sha256(crop.tobytes()).hexdigest() == digest:
                    return [x, y]
    return None


def compare_views(page, viewer, out, phase):
    size = pixels(page.screenshot(scale="css"))[0]
    # Keep the displayed frame at native size. Compare what the viewer renders,
    # including its CSS, rather than downloading the screenshot endpoint.
    viewer.set_viewport_size({"width": size[0] + 160, "height": size[1] + 240})
    frame = viewer.get_by_role("img", name="Live customer browser")
    expect(frame).to_be_visible()
    frame.scroll_into_view_if_needed()
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        target = page.screenshot(scale="css")
        size, digest = pixels(target)
        box = frame.bounding_box()
        shown = viewer.screenshot()
        origin = frame_origin(shown, box, size, digest) if box else None
        if origin is not None:
            (out / f"{phase}-target.png").write_bytes(target)
            (out / f"{phase}-watch.png").write_bytes(shown)
            return {"utc": utc(), "dimensions": size, "watchFrameOrigin": origin,
                    "targetAndViewerRgbSha256": digest}
        time.sleep(.25)
    (out / f"{phase}-target.png").write_bytes(target)
    (out / f"{phase}-viewer-mismatch.png").write_bytes(shown)
    raise ValueError(f"{phase}: rendered viewer pixels differ from the target; see {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("cdp", "target", "watch"):
        parser.add_argument(f"--{arg}", type=loopback_url, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--surface", choices=["fixture", "host"], default="fixture")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser-executable", help="test browser for a fresh viewer profile")
    parser.add_argument("--timeout", type=int, default=180, help="seconds to wait for input")
    args = parser.parse_args()
    if urlsplit(args.target).path != f"/runs/{args.run_id}" or urlsplit(args.watch).path != f"/watch/{args.run_id}":
        parser.error("target and viewer paths must contain the specified run ID")
    args.output.mkdir(parents=True, exist_ok=False)
    with sync_playwright() as p:
        remote = p.chromium.connect_over_cdp(args.cdp)
        pages = [pg for ctx in remote.contexts for pg in ctx.pages if pg.url == args.target]
        if len(pages) != 1:
            raise ValueError(f"expected exactly one matching target; found {len(pages)}")
        page = pages[0]
        session = page.context.new_cdp_session(page)
        target_id = session.send("Target.getTargetInfo")["targetInfo"]["targetId"]
        session.detach()
        if args.surface == "fixture":
            run_label = page.locator("#run")
            observed = page.locator("#observed")
            expect(observed).to_be_empty()
            expect(page.get_by_label("Test phrase")).to_have_value("")
        else:
            run_label = page.locator("#run-id")
            observed = page.get_by_role("log").get_by_text(args.nonce, exact=True).and_(
                page.locator('[data-role="user"] .message-content'))
            expect(observed).to_have_count(0)
            expect(page.get_by_test_id("composer")).to_have_value("")
        expected_label = args.run_id if args.surface == "fixture" else "Run " + args.run_id
        expect(run_label).to_have_text(expected_label)
        browser = p.chromium.launch(executable_path=args.browser_executable)
        viewer = browser.new_page(device_scale_factor=1)
        viewer.goto(args.watch)
        expect(viewer).to_have_url(args.watch)
        expect(viewer.get_by_role("heading")).to_contain_text(args.run_id)
        before = compare_views(page, viewer, args.output, "before")
        print(f"READY {utc()} target {target_id}; target and viewer agree on empty baseline", flush=True)
        expect(observed).to_have_text(args.nonce, timeout=args.timeout * 1000)
        expect(observed).to_be_in_viewport()
        if observed.text_content() != args.nonce:
            raise ValueError("submitted text differs from the exact nonce")
        expect(page).to_have_url(args.target)
        after = compare_views(page, viewer, args.output, "after")
        expect(page).to_have_url(args.target)
        expect(run_label).to_have_text(expected_label)
        expect(observed).to_be_in_viewport()
        if before["targetAndViewerRgbSha256"] == after["targetAndViewerRgbSha256"]:
            raise ValueError("no visible change")
        record = {"observer": "Playwright (read-only CDP attachment)", "targetId": target_id,
                  "runId": args.run_id, "observedText": observed.text_content(),
                  "target": args.target, "watch": args.watch, "before": before, "after": after}
        if args.surface == "host":
            response = viewer.request.get(args.target + "/events")
            if not response.ok:
                raise ValueError(f"host events returned HTTP {response.status}")
            rows = [e for e in response.json() if e["kind"] == "chat.message"
                    and e["data"].get("content") == args.nonce
                    and e["data"].get("role") == "user" and e["data"].get("source") == "composer"]
            if len(rows) != 1 or rows[0]["runId"] != args.run_id:
                raise ValueError("expected one same-run composer event with the exact nonce")
            record["composerEvent"] = rows[0]
        (args.output / "observer.json").write_text(json.dumps(record, indent=2) + "\n")
        print(json.dumps(record), flush=True)
        browser.close()


if __name__ == "__main__":
    main()
