# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10,<14"]
# ///
"""Recheck the committed target and watch screenshots without a live browser."""

import hashlib
import json
from pathlib import Path

from PIL import Image


root = Path(__file__).with_name("evidence")
for directory in (root, root / "host", root / "mcp"):
    report = json.loads((directory / "observer.json").read_text())
    run = report["runId"]
    if report["target"].split("/")[-1] != run or report["watch"].split("/")[-1] != run:
        raise ValueError(f"{run}: target and watch URL disagree")
    for phase in ("before", "after"):
        receipt = report[phase]
        width, height = receipt["dimensions"]
        # These first three recordings used the tester's original loopback viewer.
        x, y = receipt.get("watchFrameOrigin", (16, 81))
        with (Image.open(directory / f"{phase}-target.png") as target,
              Image.open(directory / f"{phase}-watch.png") as viewer):
            crop = viewer.crop((x, y, x + width, y + height)).convert("RGB")
            raw = target.convert("RGB").tobytes()
            if target.size != (width, height) or raw != crop.tobytes():
                raise ValueError(f"{run} {phase}: target and rendered viewer differ")
            if hashlib.sha256(raw).hexdigest() != receipt["targetAndViewerRgbSha256"]:
                raise ValueError(f"{run} {phase}: pixel hash differs from observer receipt")
    if report["before"]["targetAndViewerRgbSha256"] == report["after"]["targetAndViewerRgbSha256"]:
        raise ValueError(f"{run}: no change between frames")
    event = report.get("composerEvent")
    if event and (event["runId"] != run or event["kind"] != "chat.message" or event["data"] !=
                  {"role": "user", "source": "composer", "content": report["observedText"]}):
        raise ValueError(f"{run}: composer receipt differs from observed text")
    print(f"{run}  before/after target and watch pixels match")

mcp = root / "mcp"
create, gpt, fallback, final = json.loads((mcp / "calls.json").read_text())
witness = json.loads((mcp / "observer.json").read_text())
for call in (create, gpt, fallback, final):
    if call["result"]["runId"] != witness["runId"] or call["result"]["nonce"] != witness["observedText"]:
        raise ValueError("MCP call and independent observer disagree on run or nonce")
if (gpt["result"]["status"] != "blocked" or gpt["result"]["actors"] or
        fallback["arguments"]["driver"] != "playwright" or final["result"]["status"] != "passed" or
        final["result"]["actors"] != ["playwright"]):
    raise ValueError("MCP driver attribution differs from the recorded verdict")

with Image.open(mcp / "stale-viewer-mismatch.png") as viewer:
    stale = viewer.crop((16, 81, 1216, 881)).convert("RGB").tobytes()
if hashlib.sha256(stale).hexdigest() != witness["before"]["targetAndViewerRgbSha256"]:
    raise ValueError("frozen viewer did not show the pre-input frame")
print("MCP driver attribution and frozen pre-input frame match their receipts")
