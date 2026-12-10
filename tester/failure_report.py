"""Explain a failed journey using evidence from that run."""
def build_failure_report(result, timeline_rows):
    if result.get("status") != "failed":
        return None
    run_id = result["runId"]
    missed = result.get("firstFailed") or result.get("nextExpected")
    last = result.get("lastSuccessful")
    detail = result.get("detail") or "The journey ended before all checks passed."
    events = [r for r in timeline_rows if r.get("runId") == run_id]
    comparison = result.get("comparison") or {}
    proof = (result.get("passed") or {}).get(last) or {}
    after = proof.get("seq", 0) if isinstance(proof, dict) else 0
    failure = next((row for row in reversed(events)
                    if (row.get("seq") or 0) > after and (
                        row["kind"].endswith(".error") or row["data"].get("ok") is False
                        or row["data"].get("isError") is True)), None)
    observations = []
    if last:
        observations.append(f"Last verified step: {last}.")
    if missed:
        observations.append(f"First unverified step: {missed}.")
    if (missed and comparison.get("check") == missed and
            comparison.get("expected") != comparison.get("observed")):
        seq = comparison.get("seq")
        observations.append(f"The panel text differed from the tool result at event {seq}.")
        fixes = [
            f"Check whether the widget received the tool result from event {seq} in this session.",
            "If it arrived, update the displayed value from that result and rerun the same visible check.",
        ]
    elif failure:
        data = failure["data"]
        kind = failure["kind"]
        label = data.get("name") or kind
        observations.append(f"Event {failure['seq']} recorded an error for {label}.")
        if kind == "assistant.delegation.completed":
            fixes = [
                "Inspect the failed worker response before retrying the batch.",
                "If the provider reports rate limiting, lower worker concurrency and retry within the provider’s limit.",
            ]
        elif kind.startswith("tool."):
            fixes = [f"Inspect the paired request and response for {label}. Verify its arguments and session against the advertised tool schema."]
        elif kind.startswith("widget.") or kind.startswith("bridge."):
            fixes = ["Check iframe initialization and the matching host message in the trace, then retry the panel interaction."]
        else:
            fixes = [f"Inspect event {failure['seq']} and the preceding request, correct the reported error, and rerun this journey."]
    else:
        fixes = ["Replay the first unverified step while comparing the browser screenshot with the tool timeline. Check which expected event or visible state is missing."]
    base = (result.get("watchUrl") or "").rstrip("/")
    images = [i for i in result.get("evidence", []) if
              base.endswith("/watch/" + run_id) and i.get("url","").startswith(base + "/evidence/")]
    image = next((i for i in reversed(images) if i.get("label") == "failed"), None)
    if image:
        screenshot = {"status":"at failure", "url":image["url"]}
    elif images:
        screenshot = {"status":"last available before failure", "url":images[-1]["url"], "step":images[-1].get("label")}
    else:
        screenshot = {"status":"unavailable", "url":None}
    return {"runId":run_id, "whatHappened":observations, "stopReason":detail,
            "screenshot":screenshot, "potentialFixes":fixes, "timelineUrl":result.get("timelineUrl")}
