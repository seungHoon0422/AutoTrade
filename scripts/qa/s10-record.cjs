// S10 QA 녹화·자르기 (다음 스텝도 이걸 고쳐 씀).
// 실행: playwright 1.60.0(chromium-1223 캐시와 맞는 버전)을 아무 폴더에 설치한 뒤
//   NODE_PATH=<그 폴더>/node_modules node scripts/qa/s10-record.cjs [a|b|c|crops|shots|all]
// 서버: 실제 모드 웹 5173(API 8000), 가짜 모드 웹 5174(API 8001, AUTOTRADE_PRICES=fake).
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const REAL = "http://localhost:5173";
const FAKE = "http://localhost:5174";
const SHOTS = path.resolve(__dirname, "../../docs/shots");
const TMP = path.join(require("os").tmpdir(), "autotrade-qa-video");
const VIEW = { width: 1440, height: 900 };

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
let mouse = { x: 0, y: 0 };
async function glide(p, x, y, steps = 25) {
  await p.mouse.move(x, y, { steps });
  mouse = { x, y };
}
async function glideTo(p, loc, steps = 25) {
  const b = await loc.boundingBox();
  await glide(p, b.x + b.width / 2, b.y + b.height / 2, steps);
}
async function clickOn(p, loc, wait = 1200) {
  await glideTo(p, loc);
  await pause(p, 300);
  await p.mouse.down();
  await p.mouse.up();
  await pause(p, wait);
}
const btn = (p, name) => p.locator(".stock-toolbar").getByRole("button", { name, exact: true }).first();

async function record(name, fn) {
  fs.rmSync(TMP, { recursive: true, force: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: VIEW, recordVideo: { dir: TMP, size: VIEW } });
  await ctx.addInitScript(CURSOR);
  const p = await ctx.newPage();
  mouse = { x: 0, y: 0 };
  await fn(p);
  const v = p.video();
  await ctx.close();
  await b.close();
  const src = await v.path();
  const dst = path.join(SHOTS, name);
  fs.copyFileSync(src, dst);
  console.log(name, (fs.statSync(dst).size / 1e6).toFixed(2) + "MB");
}

async function sweep(p, chart, from = 0.04, to = 0.96, steps = 90) {
  const b = await chart.boundingBox();
  const y = b.y + b.height * 0.35;
  await glide(p, b.x + b.width * from, y, 20);
  await pause(p, 600);
  await glide(p, b.x + b.width * to, y, steps);
  await pause(p, 1200);
  await glide(p, b.x + b.width * 0.5, y, Math.round(steps / 2));
  await pause(p, 800);
}

// S10a: 실제 모드 삼성전자 상세
async function demoA(p) {
  await p.goto(`${REAL}/stocks/kr/005930`, { waitUntil: "networkidle" });
  await pause(p, 1500);
  const chart = p.locator(".stock-candle").first();
  await sweep(p, chart);
  await clickOn(p, btn(p, "3개월"));
  await clickOn(p, btn(p, "1년"));
  await clickOn(p, btn(p, "주봉"));
  await sweep(p, chart, 0.3, 0.96, 50);
  await clickOn(p, btn(p, "월봉"));
  await clickOn(p, btn(p, "일봉"));
  await clickOn(p, btn(p, "선"));
  await sweep(p, chart, 0.4, 0.9, 40);
  await clickOn(p, btn(p, "캔들"));
  await clickOn(p, p.locator(".ind-button"), 1000);
  const row = (n) => p.locator(".ind-menu-row", { hasText: new RegExp(`^\\s*${n}\\s*$`) }).first();
  for (const n of ["이동평균 5", "이동평균 20", "볼린저밴드", "RSI", "MACD"]) {
    const on = (await row(n).getAttribute("aria-checked")) === "true";
    if (!on) await clickOn(p, row(n), 900);
  }
  await pause(p, 600);
  await p.keyboard.press("Escape");
  await pause(p, 800);
  await sweep(p, chart, 0.2, 0.97, 80);
  for (const n of ["일봉", "주봉", "캔들", "선"]) {
    await glideTo(p, btn(p, n), 20);
    await pause(p, 1400);
  }
  await glideTo(p, p.locator(".ind-button"), 20);
  await pause(p, 1500);
}

// S10b: 가짜 모드 /stocks
async function demoB(p) {
  await p.goto(`${FAKE}/stocks`, { waitUntil: "networkidle" });
  await pause(p, 1500);
  for (const t of ["거래량", "상승률", "하락률", "시가총액", "거래대금"]) {
    await clickOn(p, p.getByRole("link", { name: t, exact: true }), 1500);
  }
  const rows = p.locator("tbody tr");
  const n = await rows.count();
  for (let i = 0; i < n; i++) {
    await glideTo(p, rows.nth(i).locator(".col-price"), 18);
    await pause(p, 1100);
  }
  await clickOn(p, rows.nth(2).locator(".col-name"), 2500);
}

// S10c: 가짜 모드 상세 1440 넓은 배치 → 375
async function demoC(p) {
  await p.goto(`${FAKE}/stocks/kr/005930?type=candle`, { waitUntil: "networkidle" });
  await pause(p, 1500);
  const head = p.locator(".head-wide");
  for (const t of ["58,500", "60,000", "49,500", "60,500"]) {
    await glideTo(p, head.getByText(t, { exact: true }).first(), 22);
    await pause(p, 1200);
  }
  for (const t of ["59,000", "500만", "2,975억", "297.5조"]) {
    await glideTo(p, head.getByText(t, { exact: true }).first(), 18);
    await pause(p, 900);
  }
  await pause(p, 500);
  const chart = p.locator(".stock-candle").first();
  await sweep(p, chart, 0.5, 0.95, 40);
  const panel = p.locator(".stock-daily-scroll").first();
  await glideTo(p, panel, 25);
  await pause(p, 800);
  for (let i = 0; i < 5; i++) { await p.mouse.wheel(0, 70); await pause(p, 350); }
  await pause(p, 900);
  for (let i = 0; i < 5; i++) { await p.mouse.wheel(0, -70); await pause(p, 250); }
  await pause(p, 800);
  await glide(p, 700, 150, 25);
  await p.mouse.wheel(0, 300);
  await pause(p, 1200);
  await p.mouse.wheel(0, -300);
  await pause(p, 1200);
  for (const w of [1280, 1100, 768, 375]) {
    await p.setViewportSize({ width: w, height: 900 });
    await pause(p, 1500);
  }
  await glide(p, 180, 300, 20);
  await p.mouse.wheel(0, 500);
  await pause(p, 1300);
  await p.mouse.wheel(0, 600);
  await pause(p, 1300);
  await p.mouse.wheel(0, -1100);
  await pause(p, 1000);
}

// 누끼(요소만)
async function crops() {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: VIEW, deviceScaleFactor: 2 });
  const p = await ctx.newPage();
  const out = (n) => path.join(SHOTS, `S10-crop-${n}.png`);
  const shot = async (loc, n, pad = 0) => {
    if (!pad) return loc.screenshot({ path: out(n) });
    const r = await loc.boundingBox();
    await p.screenshot({ path: out(n), clip: { x: r.x - pad, y: r.y - pad, width: r.width + pad * 2, height: r.height + pad * 2 } });
  };
  const chartAt = async (frac) => {
    const c = await p.locator(".stock-candle").first().boundingBox();
    await p.mouse.move(c.x + c.width * frac, c.y + c.height * 0.4, { steps: 5 });
    await p.waitForTimeout(250);
  };

  await p.goto(`${FAKE}/stocks/kr/005930?type=candle`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await shot(p.locator(".stock-toolbar").first(), "toolbar", 8);
  await btn(p, "주봉").hover();
  await p.waitForTimeout(700);
  const tt = p.locator("[role=tooltip]:visible");
  const tb = await tt.boundingBox();
  const bb = await btn(p, "주봉").boundingBox();
  const x0 = Math.min(tb.x, bb.x) - 8, y0 = bb.y - 8;
  await p.screenshot({ path: out("tooltip"), clip: { x: x0, y: y0, width: Math.max(tb.x + tb.width, bb.x + bb.width) - x0 + 8, height: tb.y + tb.height - y0 + 8 } });
  await p.mouse.move(0, 0);
  await p.locator(".ind-button").click();
  await p.waitForTimeout(300);
  for (const n of ["이동평균 5", "이동평균 20", "볼린저밴드", "RSI", "MACD"]) {
    await p.locator(".ind-menu-row", { hasText: new RegExp(`^\\s*${n}\\s*$`) }).first().click();
  }
  await p.locator(".ind-menu-row").nth(6).hover();
  await p.waitForTimeout(700);
  {
    const m = await p.locator(".ind-menu").boundingBox();
    const t = await p.locator("[role=tooltip]:visible").boundingBox();
    const ib = await p.locator(".ind-button").boundingBox();
    const x = Math.min(m.x, t.x) - 8, y = ib.y - 8;
    await p.screenshot({ path: out("indicator-menu"), clip: { x, y, width: m.x + m.width - x + 8, height: m.y + m.height - y + 8 } });
  }
  await p.keyboard.press("Escape");
  await p.mouse.move(0, 0);
  await p.waitForTimeout(300);
  await shot(p.locator(".stock-legend").first(), "chips", 8);
  await chartAt(0.86);
  await shot(p.locator(".hover-box"), "hoverbox-candle");
  await p.mouse.move(0, 0);
  {
    const c = await p.locator(".stock-candle").first().boundingBox();
    await p.screenshot({ path: out("chart-marks"), clip: { x: c.x, y: c.y, width: c.width, height: 420 } });
  }
  await p.goto(`${FAKE}/stocks/kr/005930?type=line`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await chartAt(0.6);
  await shot(p.locator(".hover-box"), "hoverbox-line");
  await p.mouse.move(0, 0);
  await shot(p.locator(".head-wide"), "head-range", 8);
  await shot(p.locator(".quote-panel").first(), "panel");

  await p.goto(`${FAKE}/stocks`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await p.locator("tbody tr").nth(1).hover();
  await p.waitForTimeout(1500);
  {
    const tabs = await p.locator(".rank-bar").first().boundingBox();
    const row = await p.locator("tbody tr").nth(3).boundingBox();
    await p.screenshot({ path: out("board-tabs"), clip: { x: tabs.x - 8, y: tabs.y - 8, width: tabs.width + 16, height: row.y + row.height - tabs.y + 16 } });
  }
  await shot(p.locator(".preview").first(), "preview", 8);
  await shot(p.locator(".strip").first(), "index-strip", 4);
  await ctx.close();
  await b.close();
  console.log("crops done");
}

// 전체 스크린샷 1440 + 375
async function shots() {
  const b = await chromium.launch();
  const save = (n) => path.join(SHOTS, n);
  // 1440
  let ctx = await b.newContext({ viewport: VIEW });
  let p = await ctx.newPage();
  await p.goto(`${FAKE}/stocks/kr/005930?type=candle`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await p.locator(".ind-button").click();
  for (const n of ["이동평균 5", "이동평균 20", "볼린저밴드", "RSI", "MACD"]) {
    await p.locator(".ind-menu-row", { hasText: new RegExp(`^\\s*${n}\\s*$`) }).first().click();
  }
  await p.keyboard.press("Escape");
  const c = await p.locator(".stock-candle").first().boundingBox();
  await p.mouse.move(c.x + c.width * 0.8, c.y + 150, { steps: 5 });
  await p.waitForTimeout(300);
  await p.screenshot({ path: save("S10a-hover-indicators-desktop.png") });
  await p.mouse.move(0, 0);
  await p.goto(`${FAKE}/stocks/kr/005930?type=candle`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await p.screenshot({ path: save("S10c-wide-1440-desktop.png"), fullPage: true });
  await p.setViewportSize({ width: 1280, height: 900 });
  await p.waitForTimeout(800);
  await p.screenshot({ path: save("S10c-wide-1280-desktop.png"), fullPage: true });
  await p.setViewportSize(VIEW);
  await p.goto(`${REAL}/stocks/kr/005930`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1500);
  await p.screenshot({ path: save("S10c-real-samsung-desktop.png"), fullPage: true });
  await p.goto(`${FAKE}/stocks/index/KS11`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await p.screenshot({ path: save("S10c-index-kospi-desktop.png"), fullPage: true });
  await p.goto(`${FAKE}/stocks`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1000);
  await p.locator("tbody tr").nth(2).hover();
  await p.waitForTimeout(1500);
  await p.screenshot({ path: save("S10b-board-desktop.png"), fullPage: true });
  await p.goto(`${REAL}/stocks`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1500);
  await p.screenshot({ path: save("S10b-real-not-connected-desktop.png"), fullPage: true });
  await ctx.close();
  // 375
  ctx = await b.newContext({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  p = await ctx.newPage();
  const cdp = await ctx.newCDPSession(p);
  await p.goto(`${FAKE}/stocks/kr/005930?type=candle`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await p.screenshot({ path: save("S10c-mobile.png"), fullPage: true });
  const ch = p.locator(".stock-candle").first();
  await ch.scrollIntoViewIfNeeded();
  const r = await ch.boundingBox();
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: r.x + 200, y: r.y + 120 }] });
  for (let i = 1; i <= 10; i++) {
    await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: r.x + 200 + i * 8, y: r.y + 120 }] });
    await p.waitForTimeout(30);
  }
  await p.screenshot({ path: save("S10a-touch-mobile.png") });
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await p.goto(`${FAKE}/stocks`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  await p.screenshot({ path: save("S10b-board-mobile.png"), fullPage: true });
  await ctx.close();
  await b.close();
  console.log("shots done");
}

(async () => {
  const what = process.argv[2] || "all";
  if (what === "a" || what === "all") await record("S10a-demo.webm", demoA);
  if (what === "b" || what === "all") await record("S10b-demo.webm", demoB);
  if (what === "c" || what === "all") await record("S10c-demo.webm", demoC);
  if (what === "crops" || what === "all") await crops();
  if (what === "shots" || what === "all") await shots();
})();
