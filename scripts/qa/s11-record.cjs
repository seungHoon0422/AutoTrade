// S11 QA 녹화·자르기·스크린샷 (s10-record.cjs를 고쳐 씀).
// 실행: playwright 1.60.0(chromium-1223 캐시와 맞는 버전)을 아무 폴더에 설치한 뒤
//   NODE_PATH=<그 폴더>/node_modules node scripts/qa/s11-record.cjs [detail|market|crops|shots|all]
// 서버: 실제 모드 웹 5173(API 8000, 토스 키), 가짜 모드 웹 5174(API 8001, AUTOTRADE_PRICES=fake, 숙련 사용자 DB).
// 실제 데이터라 값은 찍는 시각마다 다르다. 영상은 상세(삼성전자·애플)와 시장(/stocks, 홈) 두 편.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const REAL = "http://localhost:5173";
const FAKE = "http://localhost:5174";
const SHOTS = path.resolve(__dirname, "../../docs/shots");
const TMP = path.join(require("os").tmpdir(), "autotrade-qa-video-s11");
const VIEW = { width: 1440, height: 900 };
const MOBILE = { viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 };

// 헤드리스 녹화엔 마우스 커서가 안 보여서 점 하나를 그려 둔다(영상 전용).
const CURSOR = () => {
  const add = () => {
    if (document.getElementById("qa-cursor")) return;
    const d = document.createElement("div");
    d.id = "qa-cursor";
    Object.assign(d.style, {
      position: "fixed", left: "-40px", top: "-40px", width: "16px", height: "16px", borderRadius: "50%",
      background: "rgba(17,20,24,.45)", border: "2px solid #fff", outline: "1px solid rgba(17,20,24,.7)",
      pointerEvents: "none", zIndex: "2147483647", transform: "translate(-50%,-50%)",
    });
    document.body.appendChild(d);
    const mv = (e) => { d.style.left = e.clientX + "px"; d.style.top = e.clientY + "px"; };
    document.addEventListener("pointermove", mv, true);
    document.addEventListener("mousemove", mv, true);
    document.addEventListener("pointerdown", () => (d.style.background = "rgba(31,94,255,.85)"), true);
    document.addEventListener("pointerup", () => (d.style.background = "rgba(17,20,24,.45)"), true);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", add);
  else add();
};

const pause = (p, ms = 1000) => p.waitForTimeout(ms);
async function glide(p, x, y, steps = 12) {
  await p.mouse.move(x, y, { steps });
}
async function glideTo(p, loc, steps = 12) {
  const b = await loc.boundingBox();
  await glide(p, b.x + b.width / 2, b.y + b.height / 2, steps);
}
async function clickOn(p, loc, wait = 900) {
  await glideTo(p, loc);
  await pause(p, 150);
  await p.mouse.down();
  await p.mouse.up();
  await pause(p, wait);
}
const btn = (p, name) => p.locator(".stock-toolbar").getByRole("button", { name, exact: true }).first();

async function record(name, fn) {
  fs.rmSync(TMP, { recursive: true, force: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: VIEW, recordVideo: { dir: TMP, size: { width: 1280, height: 800 } } });
  await ctx.addInitScript(CURSOR);
  const p = await ctx.newPage();
  await fn(p);
  const v = p.video();
  await ctx.close();
  await b.close();
  const src = await v.path();
  const dst = path.join(SHOTS, name);
  fs.copyFileSync(src, dst);
  console.log(name, (fs.statSync(dst).size / 1e6).toFixed(2) + "MB");
}

async function sweep(p, chart, from = 0.1, to = 0.95, steps = 30) {
  const b = await chart.boundingBox();
  const y = b.y + b.height * 0.35;
  await glide(p, b.x + b.width * from, y, 8);
  await glide(p, b.x + b.width * to, y, steps);
  await pause(p, 400);
}

// 상세: 삼성전자(머리 장 상태 → 종목 정보 펼침 → 1일 분봉 → 1년 일봉 → 투자자 패널) → 애플(장 상태, 1일)
async function demoDetail(p) {
  await p.goto(`${REAL}/stocks/kr/005930?type=candle`, { waitUntil: "networkidle" });
  await pause(p, 700);
  await glideTo(p, p.locator(".head-left .mstate").first());
  await pause(p, 700);
  await clickOn(p, p.locator(".info-toggle"), 900);
  await clickOn(p, btn(p, "1일"), 1200);
  const chart = p.locator(".stock-candle").first();
  await sweep(p, chart, 0.1, 0.95, 30);
  await clickOn(p, btn(p, "1년"), 1000);
  await sweep(p, chart, 0.7, 0.98, 15);
  const inv = p.locator(".inv").first();
  await inv.scrollIntoViewIfNeeded();
  await glideTo(p, inv);
  await pause(p, 400);
  const more = p.locator(".inv-more");
  if (await more.count()) await clickOn(p, more, 900);
  await p.goto(`${REAL}/stocks/us/AAPL?type=candle`, { waitUntil: "networkidle" });
  await pause(p, 700);
  await glideTo(p, p.locator(".head-left .mstate").first());
  await pause(p, 700);
  await clickOn(p, btn(p, "1일"), 1200);
  await sweep(p, p.locator(".stock-candle").first(), 0.2, 0.97, 25);
  await glideTo(p, p.locator(".inv").first());
  await pause(p, 700);
}

// 시장: /stocks 국내 → 미국 탭, 정렬, 미리보기, 지수 줄 → 홈 시장 줄
async function demoMarket(p) {
  await p.goto(`${REAL}/stocks`, { waitUntil: "networkidle" });
  await pause(p, 600);
  await glideTo(p, p.locator(".strip").first(), 10);
  await pause(p, 600);
  await clickOn(p, p.locator(".market-tab", { hasText: "미국" }), 1300);
  await clickOn(p, p.getByRole("link", { name: "상승률", exact: true }), 1000);
  await clickOn(p, p.getByRole("link", { name: "거래대금", exact: true }), 1000);
  const rows = p.locator("tbody tr");
  for (const i of [0, 2, 4]) {
    await glideTo(p, rows.nth(i).locator(".col-price"), 8);
    await pause(p, 700);
  }
  await clickOn(p, p.locator(".market-tab", { hasText: "국내" }), 1100);
  await p.goto(`${REAL}/`, { waitUntil: "networkidle" });
  await pause(p, 700);
  await glideTo(p, p.locator(".home-market").first(), 10);
  await pause(p, 1000);
}

// 누끼(요소만)
async function crops() {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: VIEW, deviceScaleFactor: 2 });
  const p = await ctx.newPage();
  const out = (n) => path.join(SHOTS, `S11-crop-${n}.png`);
  const pad = async (loc, n, px = 8) => {
    const r = await loc.boundingBox();
    await p.screenshot({ path: out(n), clip: { x: r.x - px, y: r.y - px, width: r.width + px * 2, height: r.height + px * 2 } });
  };
  // 머리(실제 삼성전자, 장 상태 + 기준 시각) / 종목 정보 펼침
  await p.goto(`${REAL}/stocks/kr/005930`, { waitUntil: "networkidle" });
  await pause(p, 1200);
  await pad(p.locator(".head-wide"), "head");
  await p.locator(".info-toggle").click();
  await pause(p, 300);
  await pad(p.locator(".info-line"), "info-open");
  // 투자자 패널(실제 삼성전자, 펼침)
  const more = p.locator(".inv-more");
  if (await more.count()) await more.click();
  await pause(p, 300);
  await pad(p.locator(".inv").first(), "investors");
  // 머리 미국(실제 애플)
  await p.goto(`${REAL}/stocks/us/AAPL`, { waitUntil: "networkidle" });
  await pause(p, 1200);
  await pad(p.locator(".head-wide"), "head-us");
  // 배지(가짜: 투자경고 + 기간, 거래정지, ETF 2배) / 실제: 투자경고(기간 없음)
  for (const [code, n] of [["035720", "badge-warning"], ["247540", "badge-suspended"], ["122630", "badge-etf"]]) {
    await p.goto(`${FAKE}/stocks/kr/${code}`, { waitUntil: "networkidle" });
    await pause(p, 900);
    await pad(p.locator(".head-title"), n);
  }
  // 국내/미국 탭 + 장 상태 줄(실제)
  for (const [q, n] of [["", "tabs-kr"], ["?market=us", "tabs-us"]]) {
    await p.goto(`${REAL}/stocks${q}`, { waitUntil: "networkidle" });
    await pause(p, 1200);
    const tabs = await p.locator(".market-tabs").boundingBox();
    const row = await p.locator("tbody tr").nth(2).boundingBox();
    await p.screenshot({ path: out(n), clip: { x: tabs.x - 8, y: tabs.y - 8, width: row.x + row.width - tabs.x + 16, height: row.y + row.height - tabs.y + 16 } });
  }
  await pad(p.locator(".strip").first(), "index-strip", 4);
  await ctx.close();
  await b.close();
  console.log("crops done");
}

// 전체 스크린샷 1440 + 375
async function shots() {
  const b = await chromium.launch();
  const save = (n) => path.join(SHOTS, n);
  let ctx = await b.newContext({ viewport: VIEW });
  let p = await ctx.newPage();
  const full = async (url, n, wait = 1500) => {
    await p.goto(url, { waitUntil: "networkidle" });
    await pause(p, wait);
    await p.screenshot({ path: save(n), fullPage: true });
  };
  await full(`${REAL}/stocks/kr/005930`, "S11-real-samsung-desktop.png");
  await full(`${REAL}/stocks/us/AAPL`, "S11-real-aapl-desktop.png");
  await full(`${REAL}/stocks/kr/005930?range=1d&type=candle`, "S11-real-samsung-1d-desktop.png");
  await full(`${REAL}/stocks/us/AAPL?range=1d&type=candle`, "S11-real-aapl-1d-desktop.png");
  await full(`${REAL}/stocks/kr/122630`, "S11-real-etf-desktop.png");
  await full(`${REAL}/stocks`, "S11-real-stocks-kr-desktop.png");
  await full(`${REAL}/stocks?market=us`, "S11-real-stocks-us-desktop.png");
  await full(`${REAL}/`, "S11-real-home-desktop.png");
  await full(`${REAL}/stocks/index/KS11`, "S11-real-kospi-desktop.png");
  await full(`${FAKE}/stocks/kr/005930`, "S11-fake-expert-samsung-desktop.png");
  await full(`${FAKE}/stocks/kr/035720`, "S11-fake-warning-desktop.png");
  await full(`${FAKE}/stocks/us/AAPL?range=1d`, "S11-fake-aapl-1d-unsupported-desktop.png");
  await ctx.close();
  ctx = await b.newContext(MOBILE);
  p = await ctx.newPage();
  await full(`${REAL}/stocks/kr/005930`, "S11-real-samsung-mobile.png");
  await full(`${REAL}/stocks/us/AAPL?range=1d`, "S11-real-aapl-1d-mobile.png");
  await full(`${REAL}/stocks?market=us`, "S11-real-stocks-us-mobile.png");
  await full(`${REAL}/`, "S11-real-home-mobile.png");
  await full(`${FAKE}/stocks?market=us`, "S11-fake-stocks-us-mobile.png");
  await ctx.close();
  await b.close();
  console.log("shots done");
}

(async () => {
  const what = process.argv[2] || "all";
  if (what === "detail" || what === "all") await record("S11-demo-detail.webm", demoDetail);
  if (what === "market" || what === "all") await record("S11-demo-market.webm", demoMarket);
  if (what === "crops" || what === "all") await crops();
  if (what === "shots" || what === "all") await shots();
})();
