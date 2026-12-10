# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.65.3"]
# ///
"""Check inline placement against the production shell with deterministic widget events."""
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


STATIC = Path(__file__).resolve().parents[2] / "host/static"
ORIGIN = "http://127.0.0.1:19876"
RUN = "/runs/layout-check"


def exercise(browser, width, height):
    page = browser.new_page(viewport={"width": width, "height": height})
    published = False
    events = [
        {"seq": 1, "kind": "chat.message", "data": {"role": "user", "content": "Open my widget."}},
        {"seq": 2, "kind": "assistant.started", "data": {"userMessageSeq": 1}},
        {"seq": 3, "kind": "assistant.commentary", "data": {"text": "Checking the plugin."}},
        {"seq": 4, "kind": "widget.published", "data": {"uri": "ui://test/widget"}},
    ]
    panel = {"uri": "ui://test/widget", "revision": 4, "input": {}, "result": {}}

    def serve(route):
        request = urlsplit(route.request.url)
        if request.path == RUN:
            route.fulfill(path=STATIC / "index.html")
        elif request.path.startswith("/static/"):
            route.fulfill(path=STATIC / Path(request.path).name)
        elif request.path.endswith("/state"):
            after = int(parse_qs(request.query)["after"][0])
            visible = events if published else events[:3]
            route.fulfill(json={"runId": "layout-check", "scenario": "Layout check", "request": "Check inline placement above the composer", "state": "responding", "events": visible[after:], "panels": [panel] if published and after < 4 else []})
        elif request.path.endswith("/widget"):
            route.fulfill(content_type="text/html", body='<label>Draft <input></label>')
        else:
            route.abort()

    page.route(ORIGIN + "/**", serve)
    try:
        page.goto(ORIGIN + RUN)
        expect(page.locator(".turn-commentary")).to_be_visible()
        expect(page.locator(".product-name")).to_have_text("Plugin Diagnoser")
        expect(page.locator(".product-name")).to_be_in_viewport()
        published = True
        frame = page.frame_locator('[data-testid="widget"]')
        draft = frame.get_by_label("Draft")
        expect(draft).to_be_visible()
        toggle = page.locator("#panel-layout-toggle")
        for restored in (False, True):
            if restored:
                toggle.click()
                expect(page.locator("body")).to_have_attribute("data-panel-layout", "side")
                toggle.click()
            expect(page.locator("body")).to_have_attribute("data-panel-layout", "inline")
            assert page.locator("#messages > #panel iframe").count() == 1
            panel_box = page.locator("#panel").bounding_box()
            entry = page.locator("form.composer").bounding_box()
            assert panel_box["y"] + panel_box["height"] <= entry["y"] + 1, (width, height, restored, panel_box, entry)
            assert entry["y"] + entry["height"] <= height + 1, (width, height, entry)
            if restored:
                expect(draft).to_have_value("kept")
            else:
                draft.fill("kept")
        events.append({"seq": 5, "kind": "bridge.unsupported", "data": {"method": "ui/notifications/size-changed"}})
        draft.evaluate("""el => el.ownerDocument.defaultView.parent.postMessage({
            jsonrpc: "2.0", method: "ui/notifications/size-changed", params: {height: 180}
        }, "*")""")
        expect(page.locator(".panel-body")).to_have_css("height", "180px")
        expect(page.locator("#event-count")).to_have_text("5 events")
        expect(page.locator("#error")).to_be_hidden()
        for i in range(6, 26):
            events.append({"seq": i, "kind": "chat.message", "data": {"role": "user", "content": "Another follow-up."}})
        expect(page.locator("#event-count")).to_have_text("25 events")
        assert page.evaluate("document.body.scrollHeight <= Math.max(innerHeight, document.body.offsetHeight) + 1")
        events.append({"seq": 26, "kind": "bridge.unsupported", "data": {"method": "ui/unknown"}})
        expect(page.locator("#error")).to_have_text("Unsupported host method: ui/unknown")
        print(f"{width}×{height}: inline/docked layout, resize notification, document bounds, real errors")
    finally:
        page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for size in [(390, 844), (768, 640), (1280, 800)]:
            exercise(browser, *size)
        browser.close()
