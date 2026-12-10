# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["mcp==1.30.0", "httpx==0.28.1", "jsonschema==4.25.1"]
# ///
"""Exercise the Work-mode Tasting Loops adapter with two fresh run connections."""
import argparse
import asyncio
from contextlib import AsyncExitStack
import hashlib
import json
from pathlib import Path

from target import Target, TargetError, widget_uri


async def verify(path):
    async with AsyncExitStack() as cleanup:
        a, b = (Target.from_file(path) for _ in range(2))
        for target in (a, b):
            cleanup.push_async_callback(target.aclose)
        tools = await a.tools()
        panel = next((t for t in tools if t["name"] == "taste.panel"), {})
        uri = widget_uri(panel)
        if not uri:
            raise TargetError("Work check: taste.panel did not advertise a widget.")
        html = (await a.read(uri)).encode()
        digest = hashlib.sha256(html).hexdigest()
        if not uri.endswith(f"-{digest}.html") or b"ui/initialize" not in html:
            raise TargetError("Work check: resource differs from the advertised assembled widget.")

        async def open_panel(target):
            result = await target.call("taste.panel", {})
            view = result.get("structuredContent") or {}
            if (result.get("isError") or not view.get("sessionId") or not view.get("workBatchId")
                    or view.get("humanCount") != 0 or view.get("round") is not None):
                raise TargetError("Work check: expected a fresh prepared batch with zero rankings.")
            return view["sessionId"], view["workBatchId"]

        first = await open_panel(a)
        replay = await open_panel(a)
        other = await open_panel(b)
        if first != replay or other[0] == first[0] or other[1] == first[1]:
            raise TargetError("Work check: opener failed same-run replay or cross-run isolation.")
        # Deliberately invalid input on this disposable service exercises isError preservation.
        bad = await a.call("taste.panel", {"prompt": "not an opening parameter"})
        if bad.get("isError") is not True:
            raise TargetError("Work check: the target accepted an unsupported opening argument.")
        print(json.dumps(dict(toolCount=len(tools), opener=panel["name"], resourceUri=uri,
                              htmlBytes=len(html), htmlSha256=digest, sessions=[first[0], other[0]],
                              sameRunReplayed=True, distinctPreparedBatches=True, initialHumanCount=0,
                              invalidArgumentsRejected=True), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    args = parser.parse_args()
    try:
        asyncio.run(verify(args.scenario))
    except TargetError as exc:
        parser.exit(1, f"{exc}\n")
