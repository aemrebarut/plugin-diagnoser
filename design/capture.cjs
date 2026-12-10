// Run with Playwright installed. Pass a dedicated, populated local run and an output directory.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require("playwright");

async function capture(runUrl, outputDir) {
  const url = new URL(runUrl);
  assert(["127.0.0.1", "localhost"].includes(url.hostname), "Expected a local host run");
  assert.match(url.pathname, /^\/runs\/[a-zA-Z0-9_-]+$/);
  const runId = url.pathname.split("/").pop();
  const css = await fs.readFile(path.join(__dirname, "../host/static/mock.css"), "utf8");
  const browser = await chromium.launch({ channel: process.env.PD_BROWSER_CHANNEL || undefined });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const servedCss = page.waitForResponse(response => response.url().endsWith("/static/mock.css"));
    await page.goto(url.href);
    assert.equal(await (await servedCss).text(), css, "Host must serve this stylesheet");
    const panelStatus = page.locator("#panel-status");
    await page.waitForFunction(() => document.querySelector("#panel-status")?.textContent === "Connected");
    assert((await page.locator("#run-id").innerText()).includes(runId));
    const timeline = page.locator("details#timeline");
    assert.equal(await timeline.evaluate(el => el.open), false);
    const frame = page.frameLocator("iframe");
    const boardHeading = process.env.PD_PANEL_TEXT;
    if (boardHeading) await frame.getByText(boardHeading, { exact: true }).first().waitFor();
    const panelText = await frame.locator("body").innerText();
    assert(panelText.trim(), "Panel must have visible text");
    await fs.mkdir(outputDir, { recursive: true });

    const sizes = [[1440, 900], [768, 1024], [760, 900], [390, 844], [320, 640]];
    for (const [width, height] of sizes) {
      await page.setViewportSize({ width, height });
      const bounds = await page.evaluate(() => {
        const rect = selector => document.querySelector(selector).getBoundingClientRect();
        const chat = rect(".chat-pane");
        const panel = rect(".plugin-pane");
        const frame = rect("iframe");
        return {
          overflow: document.documentElement.scrollWidth - window.innerWidth,
          sideBySide: chat.right <= panel.left && chat.top === panel.top,
          stacked: chat.bottom <= panel.top,
          timelineBelowPanel: panel.bottom <= rect(".timeline-pane").top,
          frameWidth: Math.round(frame.width),
          frameHeight: Math.round(frame.height),
        };
      });
      assert.equal(bounds.overflow, 0);
      assert(width > 760 ? bounds.sideBySide : bounds.stacked);
      assert(bounds.timelineBelowPanel && bounds.frameWidth > 250 && bounds.frameHeight > 220);
      await page.mouse.move(0, 0);
      await page.evaluate(() => {
        document.activeElement.blur();
        window.scrollTo(0, 0);
      });
      if (width === 1440 || width === 390) {
        const filename = width === 1440 ? "host-desktop.png" : "host-mobile.png";
        await page.screenshot({ path: path.join(outputDir, filename) });
      }
      if (width <= 760) {
        await page.getByRole("link", { name: "Panel", exact: true }).click();
        const send = await page.getByRole("button", { name: "Send message" }).boundingBox();
        assert(send.y >= 0 && send.y + send.height <= height, "Mobile send action must stay in view");
        if (width === 390) {
          await page.mouse.move(0, 0);
          await page.screenshot({ path: path.join(outputDir, "host-mobile-panel.png") });
        }
        await page.getByRole("link", { name: "Timeline", exact: true }).click();
        assert.equal(await timeline.evaluate(el => el.open), true);
        assert.equal(await page.locator(":focus").getAttribute("id"), "timeline");
        await timeline.locator("summary").click();
        assert.equal(await timeline.evaluate(el => el.open), false);
      }
      console.log(JSON.stringify({ width, height, ...bounds }));
    }
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ runId, browser: browser.version(), panel: await panelStatus.innerText() }));
  } finally {
    await browser.close();
  }
}

const [, , runUrl, outputDir] = process.argv;
if (!runUrl || !outputDir) throw new Error("Usage: node design/capture.cjs RUN_URL OUTPUT_DIR");
capture(runUrl, outputDir).catch(error => { console.error(error); process.exitCode = 1; });
