"""Observable acceptance criteria for the two approved sprint journeys."""

OPEN = "Assistant successfully opens taste.panel"
FIRST = "Three distinct names visible in the unplaced board"
SAVE = (
    "One successful preference receipt matches the displayed round and both placements"
)
NEXT = "Different unplaced board in the same target session"
HANDOFF = "Exact submitted nonce in the composer event and visible customer transcript"


async def visible_board(page):
    # Read one frame in one DOM evaluation, so a re-render cannot mix two boards.
    handle = await page.query_selector('iframe[data-testid="widget"]')
    frame = await handle.content_frame() if handle else None
    if not frame:
        return []
    return await frame.evaluate("""() => {
        const nodes = [...document.querySelectorAll('#reference strong, #tray button[data-card] > span:first-child')];
        if (nodes.length !== 3 || nodes.some(n => !n.checkVisibility())) return [];
        const names = nodes.map(n => n.textContent.trim());
        return names.every(Boolean) && new Set(names).size === 3 ? names : [];
    }""")


def board_view(events, names):
    for e in reversed(events):
        d = e["data"]
        if e["kind"] != "tool.result" or d.get("isError"):
            continue
        view = d.get("result", {}).get("structuredContent") or {}
        board = view.get("round") or {}
        if (
            board.get("id")
            and view.get("sessionId")
            and not board.get("placement")
            and sorted(c["name"] for c in board.get("cards", [])) == sorted(names)
        ):
            return {
                "names": names,
                "roundId": board["id"],
                "sessionId": view["sessionId"],
                "humanCount": view.get("humanCount"),
                "seq": e["seq"],
            }


def receipt(events, first):
    calls = {
        e["seq"]: e["data"].get("arguments", {})
        for e in events
        if e["kind"] == "tool.call" and e["data"].get("name") == "taste.rank"
    }
    matches = []
    for e in events:
        d = e["data"]
        if (
            e["kind"] != "tool.result"
            or d.get("name") != "taste.rank"
            or d.get("isError")
        ):
            continue
        args = calls.get(d.get("callSeq"), {})
        view = d.get("result", {}).get("structuredContent") or {}
        board = view.get("round") or {}
        slots = args.get("slots") or {}
        if (
            d.get("caller") == "widget"
            and first["sessionId"] == args.get("sessionId") == view.get("sessionId")
            and first["roundId"] == args.get("roundId") == board.get("id")
            and len(slots) == 2
            and slots == (board.get("placement") or {}).get("slots")
            and isinstance(first["humanCount"], int)
            and view.get("humanCount") == first["humanCount"] + 1
        ):
            matches.append(
                {
                    "seq": e["seq"],
                    "callSeq": d["callSeq"],
                    "sessionId": view["sessionId"],
                    "roundId": board["id"],
                    "slots": slots,
                    "humanCount": view["humanCount"],
                }
            )
    successful = sum(
        e["kind"] == "tool.result"
        and e["data"].get("name") == "taste.rank"
        and not e["data"].get("isError")
        for e in events
    )
    if successful > 1:
        raise RuntimeError("More than one successful preference submission")
    return matches[0] if len(matches) == 1 else None


async def evaluate(run, events):
    passed = run["passed"]
    if run["scenario"] == "handoff":
        for e in events:
            data = e["data"]
            if (
                e["kind"] == "chat.message"
                and data.get("source") == "composer"
                and data.get("content") == run["nonce"]
                and data.get("role") == "user"
            ):
                row = (
                    run["page"]
                    .locator('#messages [data-role="user"]')
                    .get_by_text(run["nonce"], exact=True)
                )
                if await row.count() and await row.first.is_visible():
                    return {HANDOFF: {"seq": e["seq"], "text": run["nonce"]}}
        return {}
    new = {}
    if OPEN not in passed:
        for e in events:
            d = e["data"]
            if (
                e["kind"] == "tool.result"
                and d.get("caller") == "assistant"
                and d.get("name") == "taste.panel"
                and not d.get("isError")
            ):
                sid = d.get("result", {}).get("structuredContent", {}).get("sessionId")
                if not sid:
                    continue
                new[OPEN] = {"seq": e["seq"], "callSeq": d["callSeq"], "sessionId": sid}
                break
    if OPEN not in passed and OPEN not in new:
        return new
    names = await visible_board(run["page"])
    view = board_view(events, names) if names else None
    opened = passed.get(OPEN) or new[OPEN]
    if view and view["sessionId"] != opened["sessionId"]:
        raise RuntimeError("Visible board belongs to a different target session")
    first = passed.get(FIRST) or view
    if first and FIRST not in passed:
        new[FIRST] = first
    if first:
        saved = receipt(events, first)
        if saved and SAVE not in passed:
            new[SAVE] = saved
        if (
            saved
            and view
            and view["sessionId"] == first["sessionId"]
            and view["roundId"] != first["roundId"]
            and set(names) != set(first["names"])
            and view["humanCount"] == saved["humanCount"]
        ):
            new[NEXT] = view
    return new
