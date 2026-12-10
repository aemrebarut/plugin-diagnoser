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
    if "timeoutSeconds" in p and (type(p["timeoutSeconds"]) is not int or p["timeoutSeconds"] < 1):
        raise ValueError("Plan timeoutSeconds must be a positive integer")
    labels = []
    for check in p["checks"]:
        label = check["label"]
        if not isinstance(label, str) or not label.strip() or label in labels:
            raise ValueError("Each check needs a unique label")
        if "afterClick" in check:
            for field in ("afterClick", "selector", "expectedText"):
                if not isinstance(check.get(field), str) or not check[field].strip():
                    raise ValueError(f"A visible click check needs a nonempty {field}")
            if "suggestion" in check and not isinstance(check["suggestion"], str):
                raise ValueError("A click check suggestion must be text")
            if any(key in check for key in ("tool", "caller", "resultField")):
                raise ValueError(
                    "A click check compares rendered text; use a separate tool check"
                )
        else:
            if not check.get("tool") or check.get("caller") not in (
                "widget",
                "assistant",
            ):
                raise ValueError("A tool check needs a tool and caller")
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


async def check_click(run, check, events):
    label = check["label"]
    widget = run["page"].frame_locator('iframe[data-testid="widget"]')
    witnesses = run.setdefault("click_witnesses", {})
    witness = witnesses.get(label)
    if witness:
        clicked, connected, before, observed = await witness["handle"].evaluate(
            "w => [w.clicked, w.button.isConnected, w.before, w.clicked ? w.read() : null]"
        )
        if not clicked and not connected:
            await witness["handle"].dispose()
            del witnesses[label]
            witness = None
    if not witness:
        button = widget.locator(check["afterClick"])
        if not await button.is_visible():
            return {}
        # Keep a handle to this exact element. Both real pointer input and
        # keyboard activation produce a trusted click; scripted DOM clicks do not.
        handle = await button.evaluate_handle(
            """(button, selector) => {
          const doc = button.ownerDocument;
          doc.querySelector(selector); // Validate the outcome CSS selector before driving.
          function read() {
            const node = doc.querySelector(selector);
            return node?.checkVisibility({opacityProperty: true, visibilityProperty: true})
              ? node.innerText.trim() : null;
          }
          const witness = {button, clicked: false, before: null, read};
          function click(event) {
            if (!event.isTrusted) return;
            witness.before = read();
            witness.clicked = true;
            button.removeEventListener("click", click, true);
          }
          button.addEventListener("click", click, true);
          return witness;
        }""",
            check["selector"],
        )
        witnesses[label] = {"handle": handle, "seq": events[-1]["seq"] if events else 0}
        return {}
    if not clicked:
        return {}
    comparison = {
        "check": label,
        "source": "widget-click",
        "control": check["afterClick"],
        "selector": check["selector"],
        "before": before,
        "expected": check["expectedText"],
        "observed": observed,
        "suggestion": check.get("suggestion")
        or f"Check that the click handler updates {check['selector']} with the result.",
    }
    run["comparison"] = comparison
    if observed != check["expectedText"] or observed == before:
        return {}
    await witness["handle"].dispose()
    del witnesses[label]
    return {
        label: {
            "seq": witness["seq"],
            "clicked": check["afterClick"],
            "before": before,
            "visibleText": observed,
        }
    }


async def check_plan(run, events):
    previous = 0
    previous_tool = None
    for check in run["plan"]["checks"]:
        label = check["label"]
        if label in run["passed"]:
            previous = run["passed"][label]["seq"]
            previous_tool = check.get("tool")
            continue
        if "afterClick" in check:
            return await check_click(run, check, events)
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
    clicks = list(run["plan"].get("clicks", []))
    checks = [check for check in run["plan"]["checks"] if "afterClick" in check]
    frame = run["page"].frame_locator('iframe[data-testid="widget"]')
    while clicks or checks:
        if clicks and clicks[0]["after"] in run["passed"]:
            selector = clicks.pop(0)["selector"]
        elif checks and checks[0]["label"] in run.get("click_witnesses", {}):
            selector = checks.pop(0)["afterClick"]
        else:
            await asyncio.sleep(0.15)
            continue
        await frame.locator(selector).click()
        note(
            "driver.action",
            {
                "driver": "playwright",
                "action": "click widget control",
                "selector": selector,
            },
        )
