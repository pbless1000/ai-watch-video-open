// Film code-drawn scene pages frame by frame (used by render.py). Not run by hand.
//
// A scene page is an HTML file that draws one picture for any time t (in seconds) when render.py calls
// window.renderFrame(t). It may define window.setup(params) (async is fine) to load models or fonts first.
// render.py passes window.RENDER = {width, height, fps, params} before the page's own scripts run.
// If the page has <canvas id="frame">, that canvas is captured (fast, exact size); otherwise the page is
// screenshotted at the video size.
//
// Usage: node film.cjs job.json      job = {width, height, pages: [{scene, params, items: [{t, out}]}]}
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

(async () => {
  const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  const exe = process.env.RENDER_CHROMIUM || (fs.existsSync("/opt/pw-browsers/chromium") ? "/opt/pw-browsers/chromium" : undefined);
  const browser = await chromium.launch({
    executablePath: exe,
    args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--allow-file-access-from-files"],
  });
  const scale = 2;
  const page = await browser.newPage({
    viewport: { width: Math.round(job.width / scale), height: Math.round(job.height / scale) },
    deviceScaleFactor: scale,
  });
  page.on("pageerror", (e) => console.error("scene error:", e.message));
  let done = 0;
  const total = job.pages.reduce((n, p) => n + p.items.length, 0);
  for (const p of job.pages) {
    const init = { width: job.width, height: job.height, fps: job.fps, params: p.params || {} };
    await page.addInitScript((r) => { window.RENDER = r; }, init);
    await page.goto("file://" + path.resolve(p.scene));
    await page.waitForFunction(() => typeof window.renderFrame === "function", null, { timeout: 60000 });
    await page.evaluate(async (params) => { if (window.setup) await window.setup(params); }, p.params || {});
    const hasCanvas = await page.evaluate(() => !!document.getElementById("frame"));
    for (const it of p.items) {
      if (hasCanvas) {
        const data = await page.evaluate(async (t) => {
          await window.renderFrame(t);
          return document.getElementById("frame").toDataURL("image/jpeg", 0.93);
        }, it.t);
        fs.writeFileSync(it.out, Buffer.from(data.split(",")[1], "base64"));
      } else {
        await page.evaluate(async (t) => { await window.renderFrame(t); }, it.t);
        await page.screenshot({ path: it.out, type: "jpeg", quality: 93 });
      }
      done += 1;
      if (done % 60 === 0) console.log(`  ${done}/${total} frames`);
    }
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
