"""Independently correlate visible unplaced boards with receipts in the target's private trace."""
import json
import time

from browser import CheckFailed, calls, model_evidence, read_jsonl, require, result


def board(run):
    # Sample atomically. The DOM changes from two unplaced cards to zero during a rank.
    tray = run.frame.locator("#tray")
    if not tray.count() or not tray.is_visible():
        return
    names = tray.evaluate("""tray => [document.querySelector('#reference strong'),
        ...tray.querySelectorAll('button[data-card] span')].map(el =>
        el && el.checkVisibility() ? el.innerText.trim() : '')""")
    if len(names) == 3 and all(names) and len(set(names)) == 3:
        return names


def submitted_board(names, sid, rows, trace_rows):
    """Match visible names to a model-issued payload accepted by the actual target."""
    for name in ("taste.submitBatch", "taste.submitFeed"):
        receipts = {e["call"] for e in trace_rows if e.get("event") == "tool.response" and
                    e.get("tool") == name and e.get("sessionId") == sid and e.get("stage") == "accepted"}
        for e in trace_rows:
            if e.get("event") != "tool.request" or e.get("tool") != name or e["call"] not in receipts:
                continue
            target = e["arguments"]
            for batch in target.get("results", [target.get("result", {})]):
                if set(batch.get("names", {}).values()) != set(names):
                    continue
                for c in calls(rows, name, "assistant"):
                    args = c["data"]["arguments"]
                    submitted = args.get("results", [args.get("result")])
                    if args.get("sessionId") == sid and batch in submitted and result(rows, c):
                        return {"tool": name, "batch": batch["batchId"], "hostSeq": c["seq"],
                                "targetCall": e["call"], "model": model_evidence(rows, c)}


def press_continue(run):
    run.initialized()
    def pending_after_open():
        rows = run.events()
        require(not calls(rows, "taste.batch", "assistant"), "assistant claimed the opening batch before panel press")
        return any(e["kind"] == "assistant.finished" for e in rows)
    run.until("opening turn finished with a pending batch", pending_after_open)
    run.step = "press the real panel's Continue in ChatGPT button"
    run.frame.get_by_role("button", name="Continue in ChatGPT", exact=True).click()
    run.until("widget received its ui/message receipt", lambda: any(
        "Host acknowledged the message" in text for text in run.frame.locator("details li").all_text_contents()))

    def routed():
        rows = run.events()
        req = next((e for e in rows if e["kind"] == "bridge.request" and e["data"]["method"] == "ui/message"), None)
        if not req:
            return
        blocks = req["data"]["params"]["content"]
        route = json.loads(blocks[1]["text"])
        require(blocks[0]["text"] == "Generate three names." and route.get("batchId"), "unexpected panel action")
        message = next((e for e in rows if e["kind"] == "chat.message" and e["data"]["source"] == "widget"
                        and all(b["text"] in e["data"]["content"] for b in blocks)), None)
        batch = next((e for e in calls(rows, "taste.batch", "assistant") if
                      all(e["data"]["arguments"].get(k) == v for k, v in route.items())), None)
        if message and batch and result(rows, batch):
            require(req["seq"] < message["seq"] < batch["seq"], "batch did not follow panel chat turn")
            return {"request": req["seq"], "chat": message["seq"], "claim": batch["seq"], **route}
    run.until("assistant claimed batch from the panel's two content blocks", routed)


def journey(run, trace, allow_visible_retry=False):
    ready = run.initialized()
    rows = run.events()
    open_calls = calls(rows, "taste.panel", "assistant")
    require(len(open_calls) == 1, "expected a single assistant taste.panel")
    opened = result(rows, open_calls[0])
    require(opened and opened.get("sessionId"), "missing target session at open")
    sid = opened["sessionId"]
    run.proof["targetSession"] = sid

    def responses(tool):
        return [e for e in read_jsonl(trace) if e["event"] == "tool.response" and
                e["tool"] == tool and e.get("sessionId") == sid]

    require(responses("taste.panel"), "target has no matching panel receipt")
    resources = [e for e in read_jsonl(trace) if e["event"] == "resource.read" and e["uri"] == ready["uri"]]
    require(any(e["sha256"] == ready["sha256"] for e in resources),
            "iframe document bytes differ from the advertised target resource")
    run.proof["iframeSha256"] = resources[-1]["sha256"]
    next_check = 0.0

    def first_visible():
        nonlocal next_check
        names = board(run)
        if not names and time.monotonic() >= next_check:
            next_check = time.monotonic() + 3
            rows = run.events()
            failed = [e for e in rows if e["kind"] == "assistant.delegation.completed" and not e["data"]["ok"]]
            if failed and any(e["kind"] == "assistant.finished" and e["seq"] > failed[-1]["seq"] for e in rows):
                raise CheckFailed("assistant finished after failed delegation; first board missing")
        return names

    first = run.until("first three visible names", first_visible)
    run.screenshot("first-board")

    def matched_board(names):
        for e in read_jsonl(trace):
            if e.get("event") != "tool.response" or e.get("sessionId") != sid:
                continue
            view = e["result"].get("structuredContent", {})
            rnd = view.get("round") or {}
            if (len(rnd.get("cards", [])) == 3 and set(names) == {c["name"] for c in rnd["cards"]}
                    and not rnd.get("placement")):
                return {"round": rnd["id"], "humanCount": view["humanCount"]}
    old = run.until("first board matches a target receipt", lambda: matched_board(first))
    require(responses("taste.submitBatch"), "no accepted model-generated first batch on target")
    rows = run.events()
    submit = next((c for c in calls(rows, "taste.submitBatch", "assistant") if result(rows, c)), None)
    require(submit, "first batch lacks an accepted assistant call")
    completed = [e for e in rows if e["kind"] == "assistant.delegation.completed" and e["seq"] < submit["seq"]]
    assignments = [p for e in responses("taste.batch") for p in e.get("instructions", []) if
                   p["batchId"] == submit["data"]["arguments"]["result"]["batchId"]]
    require(assignments and sum(e["data"]["count"] for e in completed if e["data"]["ok"]) >=
            assignments[0]["writers"] + assignments[0]["judges"],
            "first board lacks matching target plan and successful worker count")
    run.proof["firstBatchWorkers"] = [{"seq": e["seq"], **e["data"]} for e in completed]
    run.step = "place both visible candidates and submit once"
    run.frame.locator('.row[data-slot="1"] button.slot').click()
    run.frame.locator('.row[data-slot="-1"] button.slot').click()
    run.frame.locator("#submit").click()

    def rank_receipt():
        ranks = responses("taste.rank")
        if not ranks:
            return
        require(len(ranks) == 1, "more than one accepted taste.rank")
        row = ranks[0]
        requests = [e for e in read_jsonl(trace) if e.get("event") == "tool.request" and e["call"] == row["call"]]
        target_args = requests[0]["arguments"]
        host_calls = calls(run.events(), "taste.rank", "widget")
        require(len(host_calls) == 1 and host_calls[0]["data"]["arguments"] == target_args and
                target_args["roundId"] == old["round"] and sorted(target_args["slots"].values()) == [-1, 1],
                "rank did not match the widget's two placements")
        require(row["result"]["structuredContent"]["humanCount"] == old["humanCount"] + 1,
                "target rank did not increment the human count once")
        return {"targetCall": row["call"], "round": old["round"], "hostSeq": host_calls[0]["seq"]}
    run.until("one accepted widget rank", rank_receipt)

    next_check = 0.0

    def changed():
        nonlocal next_check
        current = board(run)
        if current and set(current) != set(first):
            return current
        if allow_visible_retry and not run.proof.get("manualRefill") and time.monotonic() >= next_check:
            next_check = time.monotonic() + 2
            rows = run.events()
            turns = [e for e in rows if e["kind"] in {"assistant.started", "assistant.finished", "assistant.error"}]
            retry = run.frame.get_by_role("button", name="Retry pending naming batch", exact=True)
            if (turns and turns[-1]["kind"] == "assistant.finished" and retry.is_visible()
                    and not responses("taste.submitFeed")):
                run.proof["manualRefill"] = {"afterSeq": turns[-1]["seq"], "action": "Retry pending naming batch"}
                run.screenshot("before-manual-refill")
                retry.click()
        return None

    second = run.until("different visible unplaced board", changed)
    new = run.until("second board matches a target receipt", lambda: matched_board(second))
    require(new["round"] != old["round"] and new["humanCount"] == old["humanCount"] + 1,
            "second board did not follow the same rank")
    rows = run.events()
    for e in rows:
        if e["kind"] == "tool.call":
            require(e["data"]["arguments"].get("sessionId", sid) == sid, "tool used another target session")
    require(len(responses("taste.rank")) == 1, "duplicate rank after second board")
    messages = [e for e in rows if e["kind"] == "bridge.request" and e["data"]["method"] == "ui/message"]
    for msg in messages:
        blocks = msg["data"]["params"]["content"]
        route = json.loads(blocks[1]["text"])
        require(route["sessionId"] == sid, "panel follow-up routed to another target session")
    for label, names in (("first", first), ("second", second)):
        submitted = submitted_board(names, sid, rows, read_jsonl(trace))
        require(submitted, f"{label} visible board missing its accepted model-issued names and scores")
        run.proof[f"{label}Submission"] = submitted
    run.proof["panelMessagesObserved"] = len(messages)
    run.proof["assistantDelegations"] = [e["data"] for e in rows if e["kind"] == "assistant.delegation.completed"]
    run.proof["acceptedTargetCalls"] = {name: [e["call"] for e in responses(name)] for name in
                                       ("taste.panel", "taste.submitBatch", "taste.rank", "taste.submitFeed")}
