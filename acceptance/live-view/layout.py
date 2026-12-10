# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright"]
# ///
"""Check that the outer chat and screenshot stay still throughout one diagnosis."""
import asyncio
import base64
from pathlib import Path

from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
CAPTURES = [base64.b64encode((ROOT / "tester/evidence" / file).read_bytes()).decode()
            for file in ("openai-dice.png", "openai-dice-broken.png")]
SHELL = """<style>body{margin:0}iframe{width:100%;border:0;display:block}</style>
<div style="height:600px"></div><iframe sandbox="allow-scripts"></iframe><div style="height:1200px"></div>
<script>
const frame=document.querySelector('iframe');
const send=(method,params)=>frame.contentWindow.postMessage({jsonrpc:'2.0',method,params},'*');
window.publish=result=>send('ui/notifications/tool-result',result);
window.sizes=[];
addEventListener('message',({data})=>{
  if(data.method==='ui/initialize')frame.contentWindow.postMessage({jsonrpc:'2.0',id:data.id,result:{
     hostCapabilities:{serverTools:{}},hostContext:{displayMode:'inline'}}},'*');
  if(data.method==='ui/notifications/initialized')window.ready=true;
  if(data.method==='ui/notifications/size-changed'){
    window.sizes.push(data.params.height); frame.style.height=data.params.height+'px';
  }
});
frame.src='/widget';
</script>"""


async def check(browser, width):
    page = await browser.new_page(viewport={"width": width, "height": 740})
    await page.route("http://mock.test/", lambda r: r.fulfill(body=SHELL, content_type="text/html"))
    html = (ROOT / "tester/plugin-diagnoser-plugin/live-view.html").read_text()
    await page.route("http://mock.test/widget", lambda r: r.fulfill(body=html, content_type="text/html"))
    await page.goto("http://mock.test/")
    await page.wait_for_function("window.ready")
    widget = page.frame_locator("iframe")
    await page.evaluate("window.scrollTo(0,480)")
    state = dict(runId="layout", status="running", expectedChecks=["Open the widget", "Roll a die"],
                 completedChecks=[], nextExpected="Open the widget", driveInstructions="Test a six-sided die.")
    async def publish(label, png=None, **update):
        data = {**state, **update}
        if png:
            data["frame"] = {"source":"live" if data["status"]=="running" else "evidence","label":label}
        await page.evaluate("result=>publish(result)", {"structuredContent":data,"_meta":{"viewerPng":png}})
        if png:
            await expect(widget.locator("#frame")).to_be_visible()
            await widget.locator("#frame").evaluate("img=>img.decode()")
        await page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        y = (await widget.locator("figure").bounding_box())["y"]
        return (round(y), *await page.evaluate("()=>[document.querySelector('iframe').offsetHeight,scrollY]"))
    first = await publish("First frame", CAPTURES[0])
    await page.evaluate("sizes.length=0")
    await page.evaluate("""() => {
      send('ui/notifications/tool-input',{arguments:{}});
      publish({content:[]});
    }""")
    await page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    assert await widget.locator("figure").is_visible(), "Host notification collapsed an active viewer"
    points = [first, await publish("Replacement frame", CAPTURES[1]),
              await publish("Longer comparison", CAPTURES[1], completedChecks=["Open the widget"],
                  nextExpected="Roll a die", comparison={"expected":"on a d6","observed":"unexpected label "*14}),
              await publish("Waiting for final evidence", status="failed", firstFailed="Roll a die",
                  detail="The visible label differed. "*8, failureReport={"whatHappened":["Wrong die label."]*6,
                  "potentialFixes":["Use the sides returned by the die tool."],"stopReason":"Mismatch"}),
              await publish("Final recorded frame", CAPTURES[1], status="failed", firstFailed="Roll a die")]
    picture = await widget.locator("figure").bounding_box()
    for selector in ("#details", "#evidence"):
        box = await widget.locator(selector).bounding_box()
        assert box["y"] >= picture["y"] + picture["height"], f"{selector} overlaps the screenshot"
    await expect(widget.locator("#details #checks")).to_be_visible()
    await expect(widget.locator("#evidence #caption")).to_contain_text("Recorded")
    sizes = await page.evaluate("sizes")
    await page.close()
    print(f"{width}px: (frame top, host height, scroll) {points}; resize events {sizes}", flush=True)
    assert len(set(points))==1 and not sizes, "A run update moved the screenshot or resized the host"


async def main():
    async with async_playwright() as engine:
        browser = await engine.chromium.launch(channel="chrome")
        try:
            for width in (320, 640, 1200):
                await check(browser, width)
        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
