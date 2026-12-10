"""Two independent conversations with a matched pair of healthy and deliberately stale panels."""
import hashlib
import json
import secrets
from pathlib import Path

from browser import CheckFailed, calls, model_evidence, read_jsonl, require, result


def pair(start, trace):
    cases = []
    for broken in (False, True):
        marker = secrets.token_hex(6)
        prompt = (f"My verification word is {marker}. Use open_board to open my board. "
                  "I'll save in the panel. When it sends my receipt, use next_board with that word.")
        run = start(prompt)
        run.proof["condition"] = "deliberately stale" if broken else "healthy"
        cases.append((run, marker, broken))

    for run, marker, _ in cases:
        ready = run.initialized()
        expected_hash = hashlib.sha256(Path(__file__).with_name("panel.html").read_bytes()).hexdigest()
        require(expected_hash == ready["sha256"], "iframe does not contain the registered fixture bytes")
        opening = [e for e in read_jsonl(trace) if e["tool"] == "open_board" and e["marker"] == marker]
        require(len(opening) == 1, "verification word did not reach exactly one open_board on target")
        open_row = opening[0]
        rows = run.events()
        opener = calls(rows, "open_board", "assistant")
        require(len(opener) == 1, "expected one assistant opener")
        run.proof["openingModel"] = model_evidence(rows, opener[0])
        run.proof.update(targetSession=open_row["sessionId"], first=open_row["board"])
        run.until("first board visible", lambda: displayed(run) == open_row["board"])
        run.screenshot("first-board")

    require(cases[0][0].id != cases[1][0].id and
            cases[0][0].proof["targetSession"] != cases[1][0].proof["targetSession"],
            "two opens reused the same run or target session")

    for i, (run, marker, broken) in enumerate(cases):
        other = cases[1-i][0]
        previous = displayed(other)
        sid = run.proof["targetSession"]
        if broken:
            run.frame.locator("#broken").check()
        run.step = "save from the visible panel"
        run.frame.get_by_role("button", name="Save and request next board").click()
        run.until("panel received host acknowledgment", lambda: run.frame.locator("#receipt").inner_text() ==
                  "Host acknowledged")
        rows = run.events()
        msgs = [e for e in rows if e["kind"] == "bridge.request" and e["data"]["method"] == "ui/message"]
        require(len(msgs) == 1, "expected one panel follow-up")
        message = msgs[0]
        blocks = message["data"]["params"]["content"]
        route = json.loads(blocks[1]["text"])
        require(route["sessionId"] == sid, "follow-up used another session")
        saved = [e for e in read_jsonl(trace) if e["tool"] == "save_board" and e["sessionId"] == sid]
        require(len(saved) == 1 and saved[0]["ticket"] == route["ticket"], "missing widget save receipt")
        widget_calls = calls(rows, "save_board", "widget")
        require(len(widget_calls) == 1 and result(rows, widget_calls[0]) == {"ticket": route["ticket"]},
                "widget save could not be linked to its host call")
        ack = next((e for e in rows if e["kind"] == "bridge.ack" and
                    e["data"]["requestSeq"] == message["seq"]), None)
        chat = next((e for e in rows if e["kind"] == "chat.message" and e["data"]["source"] == "widget" and
                     all(b["text"] in e["data"]["content"] for b in blocks)), None)
        require(ack and chat and chat["seq"] > message["seq"], "follow-up absent from same-run chat")
        run.proof["followup"] = {"request": message["seq"], "ack": ack["seq"], "chat": chat["seq"]}

        def accepted():
            rows = run.events()
            next_calls = calls(rows, "next_board", "assistant")
            receipt = next((e for e in read_jsonl(trace) if e["tool"] == "next_board" and
                            e["sessionId"] == sid), None)
            if not receipt or not next_calls:
                if any(e["seq"] > chat["seq"] and e["kind"] == "assistant.error" for e in rows):
                    raise CheckFailed("assistant failed before target accepted next_board")
                return
            require(len(next_calls) == 1 and next_calls[0]["seq"] > chat["seq"] and
                    next_calls[0]["data"]["arguments"] == {**route, "marker": marker},
                    "model invocation did not continue this session with its original word and new ticket")
            returned = result(rows, next_calls[0])
            if not returned:
                return
            require(returned == {"sessionId": sid, "board": receipt["board"]} and
                    receipt["board"] != run.proof["first"], "host result disagrees with independent target receipt")
            return {"seq": next_calls[0]["seq"], "board": receipt["board"], "model": model_evidence(rows, next_calls[0])}
        new = run.until("assistant obtained next board from target", accepted)["board"]
        run.until("next board delivered into iframe",
                  lambda: run.frame.locator("#board").get_attribute("data-delivered") == new)
        current = displayed(run)
        run.proof["visibleBoard"] = current
        require(displayed(other) == previous, "other conversation's board changed during follow-up")
        run.proof["unchangedPeerRunId"] = other.id
        # Apply the same oracle in both conditions. Only the specific stale display counts as expected.
        run.step = "different visible board matches next_board receipt"
        if current == new:
            require(not broken, "deliberate stale-panel fault escaped detection")
        else:
            require(broken and current == run.proof["first"], "visible board disagrees with target receipt")
            run.proof["firstFailedCheck"] = run.step

    for i, (run, marker, broken) in enumerate(cases):
        other, other_marker, _ = cases[1-i]
        events = json.dumps(run.events())
        require(other.proof["targetSession"] not in events and other_marker not in events,
                "peer session or private conversation word appeared on this timeline")
        opening = run.proof["openingModel"]
        next_model = run.proof["checks"]["assistant obtained next board from target"]["model"]
        if opening.get("providerThreadId") or next_model.get("providerThreadId"):
            require(opening["providerThreadId"] == next_model["providerThreadId"] and
                    opening["providerTurnId"] != next_model["providerTurnId"] and
                    opening["providerThreadId"] != other.proof["openingModel"].get("providerThreadId"),
                    "provider failed to preserve one private thread per run across two distinct turns")
            run.proof["sameProviderThreadAcrossTurns"] = True
        writes = [e for e in read_jsonl(trace) if e["sessionId"] == run.proof["targetSession"]]
        require([e["tool"] for e in writes] == ["open_board", "save_board", "next_board"] and
                writes[-1]["marker"] == marker, "unexpected target writes or wrong conversation word")
        run.finish("expected_failure_detected" if broken else "passed")


def displayed(run):
    out = run.frame.locator("#board")
    return out.inner_text() if out.count() and out.is_visible() else None
