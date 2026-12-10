"""Creator-defined browser checks for other locally configured host scenarios."""

import asyncio
import json


def load_plan(path):
    p = json.loads(path.read_text())
    if not isinstance(p.get("scenario"), str) or p["scenario"] in (
        "handoff",
        "tasting-loops",
    ):
        raise ValueError("Use a unique host scenario name for a custom plan")
    if not p.get("checks"):
        raise ValueError("A plan needs ordered checks")
    labels = []
    for check in p["checks"]:
        label = check["label"]
        if (
            not label
            or label in labels
            or not check.get("tool")
            or check.get("caller") not in ("widget", "assistant")
        ):
            raise ValueError("Each check needs a unique label, tool and caller")
        if bool(check.get("selector")) != bool(check.get("resultField")):
            raise ValueError(
                "A visible receipt check needs a widget selector and a resultField"
            )
        labels.append(label)
    for step in p.get("clicks", []):
        if step.get("after") not in labels or not step.get("selector"):
            raise ValueError(
                "Each widget click needs an earlier check label and a selector"
            )
    return p


async def check_plan(run, events):
    previous = 0
    previous_tool = None
    for check in run["plan"]["checks"]:
        label = check["label"]
        if label in run["passed"]:
            previous = run["passed"][label]["seq"]
            previous_tool = check["tool"]
            continue
        for e in events:
            d = e["data"]
            same_receipt_view = (
                e["seq"] == previous
                and check.get("selector")
                and previous_tool == check["tool"]
            )
            if (
                (e["seq"] <= previous and not same_receipt_view)
                or e["kind"] != "tool.result"
                or d.get("isError")
                or d.get("name") != check["tool"]
                or d.get("caller") != check["caller"]
            ):
                continue
            proof = {
                "seq": e["seq"],
                "callSeq": d["callSeq"],
                "tool": d["name"],
                "caller": d["caller"],
            }
            if check.get("selector"):
                expected = (
                    d["result"].get("structuredContent", {}).get(check["resultField"])
                )
                widget = run["page"].frame_locator('iframe[data-testid="widget"]')
                text = widget.locator(check["selector"])
                if (
                    not isinstance(expected, str)
                    or not expected
                    or not await text.is_visible()
                ):
                    continue
                observed = (await text.inner_text()).strip()
                run["comparison"] = {
                    "check": label,
                    "seq": e["seq"],
                    "expected": expected,
                    "observed": observed,
                }
                if observed != expected:
                    continue
                proof["visibleText"] = observed
            return {label: proof}
        break
    return {}


async def drive_plan(run, note):
    for step in run["plan"].get("clicks", []):
        while step["after"] not in run["passed"]:
            await asyncio.sleep(0.15)
        frame = run["page"].frame_locator('iframe[data-testid="widget"]')
        await frame.locator(step["selector"]).click()
        note(
            "driver.action",
            {
                "driver": "playwright",
                "action": "click widget control",
                "selector": step["selector"],
            },
        )
