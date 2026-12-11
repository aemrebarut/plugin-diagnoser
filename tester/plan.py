"""Creator-defined browser checks for other locally configured host scenarios."""

import asyncio
import json
import re


def load_plan(path):
    return validate_plan(json.loads(path.read_text()))


def validate_plan(p):
    if not isinstance(p.get("scenario"), str) or p["scenario"] in (
        "handoff",
        "tasting-loops",
    ):
        raise ValueError("Use a unique host scenario name for a custom plan")
    if not p.get("checks"):
        raise ValueError("A plan needs ordered checks")
    if "timeoutSeconds" in p and (
        type(p["timeoutSeconds"]) is not int or p["timeoutSeconds"] < 1
    ):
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
            if "expectedLabels" in check:
                values = check["expectedLabels"]
                if (
                    not isinstance(values, list)
                    or not values
                    or not all(isinstance(v, str) and v.strip() for v in values)
                    or len(set(values)) != len(values)
                    or not check.get("selector")
                    or not check.get("resultJsonField")
                ):
                    raise ValueError(
                        "Label checks need distinct labels, a container selector and a resultJsonField"
                    )
                if "renderTimeoutSeconds" in check and (
                    type(check["renderTimeoutSeconds"]) is not int
                    or check["renderTimeoutSeconds"] < 1
                ):
                    raise ValueError("renderTimeoutSeconds must be a positive integer")
            elif bool(check.get("selector")) != bool(check.get("resultField")):
                raise ValueError(
                    "A visible receipt check needs a widget selector and a resultField"
                )
        if "followUp" in check and (
            not labels
            or not check.get("expectedLabels")
            or not isinstance(check["followUp"], str)
            or not check["followUp"].strip()
        ):
            raise ValueError(
                "A follow-up requires a previous check, a message and a visible label check"
            )
        labels.append(label)
    for step in p.get("clicks", []):
        if step.get("after") not in labels or not step.get("selector"):
            raise ValueError(
                "Each widget click needs an earlier check label and a selector"
            )
    return p


async def check_rendered_labels(run, check, events, receipt, proof, previous):
    message = check.get("followUp") or run["plan"].get("request") or run["request"]
    start = next(
        (
            e
            for e in events
            if e["seq"] > previous
            and e["kind"] == "chat.message"
            and e["data"].get("role") == "user"
            and e["data"].get("source") == "composer"
            and e["data"].get("content") == message
        ),
        None,
    )
    turn = next(
        (
            e
            for e in reversed(events)
            if e["kind"] == "assistant.started" and e["seq"] < proof["callSeq"]
        ),
        None,
    )
    if not start or not turn or turn["data"].get("userMessageSeq") != start["seq"]:
        return {}
    expected = check["expectedLabels"]
    source = None
    for block in receipt["result"].get("content", []):
        if block.get("type") == "text":
            try:
                payload = json.loads(block["text"])
            except (ValueError, TypeError):
                continue
            if isinstance(payload, dict) and isinstance(
                payload.get(check["resultJsonField"]), str
            ):
                source = payload[check["resultJsonField"]]
                break
    if not source or not all(
        re.search(r"\b" + re.escape(label) + r"\b", source) for label in expected
    ):
        return {}
    publication = next(
        (
            e
            for e in events
            if e["kind"] == "widget.published"
            and e["data"].get("callSeq") == proof["callSeq"]
        ),
        None,
    )
    delivery = next(
        (
            e
            for e in events
            if publication
            and e["kind"] == "widget.notified"
            and e["data"].get("revision") == publication["seq"]
            and "ui/notifications/tool-result" in e["data"].get("methods", [])
        ),
        None,
    )
    if not delivery:
        return {}
    widget = run["page"].frame_locator('iframe[data-testid="widget"]')
    container = widget.locator(check["selector"])
    if not await container.is_visible():
        return {}
    # Measure the positions of the rendered stage labels in the widget's own document.
    # The toolbar, chat transcript and raw tool payload cannot supply browser evidence.
    candidates = list(
        dict.fromkeys(
            label
            for step in run["plan"]["checks"]
            for label in step.get("expectedLabels", [])
        )
    )
    observed = await container.evaluate(
        """(root, labels) => {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      const found = [];
      for (let node; (node = walker.nextNode());) {
        const label = node.textContent.trim();
        if (!labels.includes(label) ||
            !node.parentElement.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        const rect = range.getBoundingClientRect();
        if (rect.width && rect.height) found.push({label, x: rect.x + rect.width / 2});
      }
      return found.sort((a, b) => a.x - b.x).map(p => p.label);
    }""",
        candidates,
    )
    run["comparison"] = {
        "check": check["label"],
        "seq": proof["seq"],
        "expected": expected,
        "observed": observed,
    }
    if observed != expected:
        if "renderTimeoutSeconds" in check:
            now = asyncio.get_running_loop().time()
            since = run.setdefault("label_waits", {}).setdefault(proof["seq"], now)
            if now - since >= check["renderTimeoutSeconds"]:
                await container.scroll_into_view_if_needed()
                raise RuntimeError(
                    f"After widget notification {delivery['seq']}, expected {' → '.join(expected)}; "
                    f"rendered {' → '.join(observed) or '(no stage labels)'}. "
                    "Apply each new tool result to the mounted diagram, including revisions after the first render."
                )
        return {}
    return {
        check["label"]: {
            **proof,
            "userMessageSeq": start["seq"],
            "notificationSeq": delivery["seq"],
            "visibleLabels": observed,
        }
    }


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
                and check.get("resultField")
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
            if "expectedLabels" in check:
                verified = await check_rendered_labels(
                    run, check, events, d, proof, previous
                )
                if verified:
                    return verified
                continue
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
    followups = [
        (prior["label"], step["followUp"])
        for prior, step in zip(run["plan"]["checks"], run["plan"]["checks"][1:])
        if "followUp" in step
    ]
    frame = run["page"].frame_locator('iframe[data-testid="widget"]')
    while clicks or checks or followups:
        if followups and any(
            image["label"] == followups[0][0] for image in run.get("images", [])
        ):
            _, message = followups.pop(0)
            await run["page"].get_by_test_id("composer").fill(message)
            await run["page"].get_by_test_id("send").click()
            note(
                "driver.action",
                {
                    "driver": "playwright",
                    "action": "send follow-up",
                    "message": message,
                },
            )
            continue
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
