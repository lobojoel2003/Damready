// Capture the README screenshots from a running Damready with the demo loaded.
//
//   python manage.py seed_demo
//   python manage.py runserver
//   node scripts/screenshots.cjs                 # writes docs/images/*.png
//
// Environment: BASE_URL (default http://127.0.0.1:8000), OUT_DIR (default
// docs/images), SCALE (device scale factor, default 2), CHECK=1 to only
// report console errors and HTTP failures without writing images.
const { chromium } = require("playwright");
const { mkdirSync } = require("node:fs");
const { join } = require("node:path");

(async () => {

const BASE = process.env.BASE_URL || "http://127.0.0.1:8000";
const OUT = process.env.OUT_DIR || "docs/images";
const SCALE = Number(process.env.SCALE || 2);
const CHECK = process.env.CHECK === "1";
const PLAN = process.env.PLAN_ID || "1";

const pages = [
  { name: "landing", path: "/", auth: false, height: 900 },
  { name: "dashboard", path: "/dashboard/", height: 640 },
  { name: "plan-overview", path: `/plans/${PLAN}/`, height: 1100 },
  { name: "find-dam", path: "/dams/new/", height: 720, type: { selector: "#q", text: "Willow" } },
  { name: "flowchart-builder", path: `/plans/${PLAN}/flowchart/imminent/`, height: 1250, wait: "#preview svg" },
  { name: "flood-map", path: `/plans/${PLAN}/map/`, height: 900, wait: ".maplibregl-canvas", settle: 2500 },
  { name: "contacts", path: `/plans/${PLAN}/contacts/`, height: 1000 },
  { name: "upkeep", path: `/plans/${PLAN}/upkeep/`, height: 1350 },
  { name: "dam", path: "/dams/1/", height: 1000 },
  { name: "plan-text", path: `/plans/${PLAN}/text/`, height: 900 },
  { name: "publish", path: `/plans/${PLAN}/publish/`, height: 900 },
  { name: "holders", path: `/plans/${PLAN}/holders/`, height: 800 },
  { name: "settings", path: `/plans/${PLAN}/settings/`, height: 800 },
  { name: "flowchart-l1", path: `/plans/${PLAN}/flowchart/nonfailure/`, height: 900, wait: "#preview svg" },
];

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1360, height: 900 }, deviceScaleFactor: SCALE });
const problems = [];
const page = await context.newPage();
page.on("console", (msg) => { if (msg.type() === "error") problems.push(`${page.url()} console: ${msg.text()}`); });
page.on("pageerror", (err) => problems.push(`${page.url()} pageerror: ${err.message}`));
page.on("response", (res) => {
  const url = res.url();
  if (url.startsWith(BASE) && res.status() >= 400) problems.push(`${res.status()} ${url}`);
});

if (!CHECK) mkdirSync(OUT, { recursive: true });

async function shoot(entry) {
  await page.setViewportSize({ width: 1360, height: entry.height || 900 });
  await page.goto(BASE + entry.path, { waitUntil: "networkidle" });
  if (entry.type) {
    await page.fill(entry.type.selector, entry.type.text);
    await page.waitForTimeout(900);
  }
  if (entry.wait) await page.waitForSelector(entry.wait, { timeout: 15000 });
  if (entry.settle) await page.waitForTimeout(entry.settle);
  if (!CHECK) await page.screenshot({ path: join(OUT, `${entry.name}.png`) });
}

for (const entry of pages.filter((p) => p.auth === false)) await shoot(entry);
await page.goto(`${BASE}/accounts/login/`);
await page.fill("#id_username", process.env.DEMO_USER || "demo");
await page.fill("#id_password", process.env.DEMO_PASSWORD || "damready-demo");
await Promise.all([page.waitForNavigation(), page.click("button[type=submit]")]);
for (const entry of pages.filter((p) => p.auth !== false)) await shoot(entry);

await browser.close();
// Basemap tiles are external and may be blocked where this runs; ignore those.
const real = problems.filter((p) => !/basemap|tile|ERR_TUNNEL|net::/i.test(p));
if (real.length) {
  console.error(real.join("\n"));
  process.exit(1);
}
console.log(CHECK ? "All pages loaded without errors." : `Screenshots written to ${OUT}/`);
})();
