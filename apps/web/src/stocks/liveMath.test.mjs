// node --test apps/web/src/stocks/liveMath.test.mjs — S11 장 상태 라벨, 한국 시각 글자, 폴링 간격, 지금 값 덧씌우기
import assert from "node:assert/strict";
import { test } from "node:test";
import { boardDelay, changedCells, clock, isOpen, mergeLive, minuteLabel, minuteTail, previewView, minuteTime, nextDelay, nextDelayFor, phaseLabel } from "./liveMath.ts";

const NOW = Date.parse("2026-12-04T20:00:00+09:00"); // 가짜 시계 (D74)

test("장 상태 라벨: 국내는 통합 시간 하나, 미국은 세션 이름", () => {
  assert.equal(phaseLabel("kr", "before"), "장 전");
  assert.equal(phaseLabel("kr", "regular"), "장 중");
  assert.equal(phaseLabel("kr", "after"), "장 중");
  assert.equal(phaseLabel("kr", "closed"), "장 마감");
  assert.equal(phaseLabel("kr", "holiday"), "휴장");
  assert.equal(phaseLabel("us", "pre"), "프리마켓");
  assert.equal(phaseLabel("us", "day"), "데이마켓");
  assert.equal(phaseLabel("us", "closed"), "장 마감");
});

test("기준 시각: 한국 시각, 오늘이 아니면 날짜 붙임", () => {
  assert.equal(clock("2026-12-04T15:30:00+09:00", NOW), "15:30");
  assert.equal(clock("2026-12-04T01:30:00-05:00", NOW), "15:30"); // 미국 시각 ISO도 한국 시각으로
  assert.equal(clock("2026-12-03T15:30:00+09:00", NOW), "12월 3일 15:30");
  assert.equal(minuteLabel("2026-12-04T09:01:00+09:00", true), "09:01");
  assert.equal(minuteLabel("2026-12-04T09:01:00+09:00", false), "12월 4일 09:01");
});

test("분봉 시간 값: UTC로 읽으면 한국 시각", () => {
  const t = new Date(minuteTime("2026-12-04T09:01:00+09:00") * 1000);
  assert.equal(t.getUTCHours(), 9);
  assert.equal(t.getUTCMinutes(), 1);
});

const panel = (phase, next, extra = {}) => ({
  state: "ok",
  source: "fake",
  as_of: null,
  stale: false,
  data: { price: 1, at: null, prev: null, change: null, change_pct: null, bar: null, in_progress: false, decimals: 0,
    session: phase ? { market: "kr", day: "2026-12-04", phase, next_change: next } : null },
  ...extra,
});

test("폴링: 열림 15초, 닫힘은 다음 상태 바뀐 뒤, 연결 안 됨·안 줘요는 안 부름", () => {
  assert.equal(isOpen({ phase: "pre" }), true);
  assert.equal(isOpen({ phase: "closed" }), false);
  assert.equal(nextDelay(panel("regular", null), NOW), 15_000);
  assert.equal(nextDelay(panel("regular", null), NOW, 30_000), 30_000);
  // 장 마감 20:00 → 다음 08:00(12시간 뒤)이지만 최대 6시간
  assert.equal(nextDelay(panel("closed", "2026-12-07T08:00:00+09:00"), NOW), 6 * 3600_000);
  assert.equal(nextDelay(panel("closed", "2026-12-04T20:10:00+09:00"), NOW), 602_000);
  assert.equal(nextDelay(panel(null, null), NOW, 60_000), 60_000); // 환율: 장 상태 없음
  assert.equal(nextDelay({ ...panel(null, null), state: "not_connected", data: null }, NOW), null);
  assert.equal(nextDelay({ ...panel(null, null), state: "unsupported", data: null }, NOW), null);
});

const day = (date, close) => ({ date, open: close, high: close, low: close, close, volume: 10, change: null, change_pct: null });

test("지금 값 덧씌우기: 머리, 52주, 일봉 끝 봉, 일별 시세 맨 위", () => {
  const data = {
    name: "가짜",
    decimals: 0,
    last: { date: "2026-12-04", open: 59000, high: 60000, low: 58500, close: 59500, volume: 5_000_000 },
    prev: { date: "2026-12-03", close: 59000 },
    change: 500,
    change_pct: 0.85,
    w52: { high: { date: "2026-01-02", price: 62000 }, low: { date: "2026-03-02", price: 48000 } },
    chart: {
      range: "1y", interval: "d", from: 0,
      bars: [["2026-12-03", 59000, 59000, 59000, 59000, 1], ["2026-12-04", 59000, 60000, 58500, 59500, 5]],
      first: { date: "2026-12-03", close: 59000 }, last: { date: "2026-12-04", close: 59500 },
      high: { date: "2026-12-04", price: 60000 }, low: { date: "2026-12-04", price: 58500 }, change: 500, change_pct: 0.85,
    },
    days: [day("2026-12-04", 59500), day("2026-12-03", 59000)],
    experience: "beginner",
  };
  const live = {
    price: 63000, at: "2026-12-04T10:00:00+09:00", prev: { date: "2026-12-03", close: 59000 }, change: 4000, change_pct: 6.78,
    bar: { date: "2026-12-04", open: 59000, high: 63500, low: 58500, close: 63000, volume: 6_000_000 },
    in_progress: true, session: null, decimals: 0,
  };
  const out = mergeLive(data, live);
  assert.equal(out.last.close, 63000);
  assert.equal(out.change, 4000);
  assert.deepEqual(out.w52.high, { date: "2026-12-04", price: 63500 });
  assert.deepEqual(out.chart.bars[1], ["2026-12-04", 59000, 63500, 58500, 63000, 6_000_000]);
  assert.equal(out.chart.change, 4000);
  assert.equal(out.chart.change_pct, 6.78);
  assert.equal(out.days[0].close, 63000);
  assert.equal(out.days[0].change, 4000);
  assert.equal(out.days.length, 2);
  assert.equal(mergeLive(data, null), data);
  // 분봉 차트는 그대로
  const minute = { ...data, chart: { ...data.chart, range: "1d", interval: "min" } };
  assert.equal(mergeLive(minute, live).chart, minute.chart);
});

// ---- S12b 표 갱신 (D120·D121) ----

const sess = (phase, next = null) => ({ market: "kr", day: "2026-12-04", phase, next_change: next });

test("nextDelayFor: 모양과 무관한 주기. 열림 15초, 닫힘 다음 상태 뒤, 값 없음·상태 모름 15초", () => {
  assert.equal(nextDelayFor(sess("regular"), true, NOW), 15_000);
  assert.equal(nextDelayFor(sess("closed", "2026-12-04T20:10:00+09:00"), true, NOW), 602_000);
  assert.equal(nextDelayFor(sess("closed", "2026-12-04T20:10:00+09:00"), false, NOW), 15_000); // 실패 → 다음 주기
  assert.equal(nextDelayFor(null, true, NOW), 15_000);
  assert.equal(nextDelayFor(sess("holiday"), true, NOW), 6 * 3600_000); // next_change 없음
});

const board = (state, phase, next = null) => ({ state, market: "kr", sort: "amount", as_of: null, stale: false, currency: "KRW",
  amount_currency: "KRW", decimals: 0, session: phase ? sess(phase, next) : null, rows: [], experience: "beginner" });

test("boardDelay: 키 없음 멈춤, 받지 못함 15초, 장 마감 = 다음 상태 바뀐 뒤(폴링 0)", () => {
  assert.equal(boardDelay(board("not_connected", null), NOW), null);
  assert.equal(boardDelay(board("unavailable", null), NOW), 15_000);
  assert.equal(boardDelay(board("ok", "regular"), NOW), 15_000);
  assert.equal(boardDelay(board("ok", "after"), NOW), 15_000);
  assert.equal(boardDelay(board("ok", "closed", "2026-12-07T08:00:00+09:00"), NOW), 6 * 3600_000);
  // D134: 전날 종가 못 받은 행이 있으면 장 밖이어도 15초 뒤 다시
  assert.equal(boardDelay({ ...board("ok", "closed", "2026-12-07T08:00:00+09:00"), pending: true }, NOW), 15_000);
});

const row = (code, price, pct, amount, volume, cap) => ({ rank: 1, code, name: code, exchange: "KOSPI", price, change_pct: pct,
  amount, volume, market_cap: cap });
// 화면 글자 흉내: 거래량은 만 단위로 뭉개서 같은 글자가 되는 경우를 만든다
const text = (r) => ({ price: String(r.price), pct: String(r.change_pct), amount: String(r.amount), volume: String(Math.floor(r.volume / 10_000)),
  cap: String(r.market_cap) });

test("changedCells: 같은 코드끼리 화면 글자 비교, 오름·내림·중립, 처음·새 종목은 없음", () => {
  const prev = [row("005930", 59500, 0.85, 100, 5_000_000, 900), row("000660", 99900, -0.89, 200, 3_000_000, 800)];
  assert.equal(changedCells(null, prev, text).size, 0); // 처음·탭 바꿈
  // 순서 바뀜 + 005930 내림, 000660 거래량만 늘었지만 글자 같음(만 단위), 새 종목 035720
  const next = [row("000660", 99900, -0.89, 200, 3_000_100, 800), row("005930", 59000, 0, 150, 5_010_000, 890), row("035720", 1, 1, 1, 1, 1)];
  const out = changedCells(prev, next, text);
  assert.deepEqual([...out.keys()], ["005930"]);
  assert.deepEqual(out.get("005930"), { price: "down", pct: "down", amount: "flat", volume: "flat", cap: "down" });
  const up = changedCells(prev, [row("005930", 60000, 1.69, 100, 5_000_000, 910)], text);
  assert.deepEqual(up.get("005930"), { price: "up", pct: "up", cap: "up" });
  assert.equal(changedCells(prev, prev, text).size, 0); // stale·실패 뒤 같은 값
});

// ---- S12c 상세 같은 값 (D122) ----

const live2 = (bar, minutes) => ({ price: bar.close, at: null, prev: { date: "2026-12-03", close: 59000 }, change: bar.close - 59000,
  change_pct: 0, bar, in_progress: true, session: null, decimals: 0, ...(minutes ? { minutes } : {}) });
const weekData = (interval, bars, todayBar) => ({
  name: "가짜", decimals: 0, last: { date: "2026-12-04", open: 59000, high: 60000, low: 58500, close: 59500, volume: 100 },
  prev: { date: "2026-12-03", close: 59000 }, change: 500, change_pct: 0.85,
  w52: { high: { date: "2026-01-02", price: 62000 }, low: { date: "2026-03-02", price: 48000 } },
  chart: { range: "1y", interval, from: 0, bars, today_bar: todayBar, first: { date: bars[0][0], close: 50000 },
    last: { date: "2026-12-04", close: 59500 }, high: { date: "2026-01-02", price: 62000 }, low: { date: "2026-03-02", price: 48000 },
    change: 9500, change_pct: 19 },
  days: [], experience: "beginner",
});

test("mergeLive 주봉: 같은 주 끝 묶음 = 고 max, 저 min, 종 지금, 거래량 = 묶음 − 오늘 몫 + 지금. 다시 덧씌워도 같음", () => {
  // 2026-11-30(월)~12-04(금) 묶음: 거래량 500 중 오늘(12-04) 몫 100
  const data = weekData("w", [["2026-11-23", 1, 1, 1, 1, 10], ["2026-11-30", 57000, 60000, 56500, 59500, 500]],
    ["2026-12-04", 59000, 60000, 58500, 59500, 100]);
  const bar = { date: "2026-12-04", open: 59000, high: 63000, low: 58000, close: 62500, volume: 160 };
  const once = mergeLive(data, live2(bar));
  assert.deepEqual(once.chart.bars[1], ["2026-11-30", 57000, 63000, 56500, 62500, 560]);
  assert.deepEqual(once.chart.high, { date: "2026-12-04", price: 63000 });
  assert.equal(once.chart.change, 12500);
  const twice = mergeLive(once, live2({ ...bar, close: 62000, volume: 170 }));
  assert.deepEqual(twice.chart.bars[1], ["2026-11-30", 57000, 63000, 56500, 62000, 570]); // 오늘 몫을 두 번 빼지 않음
  // 새 주의 첫날(12-07 월) → 새 묶음
  const next = mergeLive(once, live2({ date: "2026-12-07", open: 62000, high: 62100, low: 61900, close: 62000, volume: 5 }));
  assert.deepEqual(next.chart.bars[2], ["2026-12-07", 62000, 62100, 61900, 62000, 5]);
  // 같은 주인데 오늘 몫이 묶음에 아직 없음(서버 마지막 일봉이 전날) → 더함
  const add = mergeLive(weekData("w", [["2026-11-30", 57000, 60000, 56500, 59000, 400]], ["2026-12-03", 1, 1, 1, 59000, 50]), live2(bar));
  assert.deepEqual(add.chart.bars[0], ["2026-11-30", 57000, 63000, 56500, 62500, 560]);
});

test("mergeLive 월봉: 같은 달 끝 묶음", () => {
  const data = weekData("m", [["2026-12-01", 58000, 60000, 57000, 59500, 300]], ["2026-12-04", 59000, 60000, 58500, 59500, 100]);
  const out = mergeLive(data, live2({ date: "2026-12-04", open: 59000, high: 60000, low: 56000, close: 56500, volume: 120 }));
  assert.deepEqual(out.chart.bars[0], ["2026-12-01", 58000, 60000, 56000, 56500, 320]);
});

const m = (hm, c) => [`2026-12-04T${hm}:00+09:00`, c, c + 50, c - 50, c, 1000];

test("mergeLive 1일 분봉 꼬리: tail 봉부터 바꿔 끼움, 다른 날이면 통째로, 최고·최저·등락 다시", () => {
  const data = { ...weekData("d", [["2026-12-04", 1, 1, 1, 1, 1]], null),
    chart: { range: "1d", interval: "min", state: "ok", day: "2026-12-04", today: true, from: 0,
      bars: [m("09:01", 59750), m("09:02", 59800), m("09:03", 59700)],
      first: { date: "x", close: 59750 }, last: { date: "x", close: 59700 }, high: { date: "x", price: 59850 }, low: { date: "x", price: 59650 },
      change: -50, change_pct: -0.08 } };
  const bar = { date: "2026-12-04", open: 59000, high: 60000, low: 58500, close: 60000, volume: 1 };
  const out = mergeLive(data, live2(bar, { day: "2026-12-04", today: true, bars: [m("09:03", 59900), m("09:04", 60000)] }));
  assert.deepEqual(out.chart.bars.map((b) => b[4]), [59750, 59800, 59900, 60000]);
  assert.deepEqual(out.chart.high, { date: "2026-12-04T09:04:00+09:00", price: 60050 });
  assert.equal(out.chart.change, 250);
  assert.equal(out.chart.last.close, out.last.close); // 마지막 분봉 = 머리 (가짜 공식)
  assert.equal(minuteTail(out.chart), "2026-12-04T09:04:00+09:00");
  // 다른 날 → 통째로
  const other = mergeLive(data, live2(bar, { day: "2026-12-07", today: true, bars: [["2026-12-07T09:01:00+09:00", 1, 1, 1, 1, 1]] }));
  assert.equal(other.chart.bars.length, 1);
  assert.equal(other.chart.day, "2026-12-07");
  assert.equal(minuteTail({ ...data.chart, bars: [], state: "unavailable" }), "1970-01-01T00:00:00+00:00");
  assert.equal(minuteTail({ ...data.chart, state: "unsupported" }), null);
  assert.equal(minuteTail(weekData("d", [["2026-12-04", 1, 1, 1, 1, 1]], null).chart), null);
});

// ---- S12d 미리보기 (D123) ----

test("previewView: 응답 전엔 표 값만, 오면 상세 머리와 같은 식 (가짜 005930 1일 범위 58,500~60,000, 현재가 59,500)", () => {
  const r = row("005930", 59500, 0.85, 297_500_000_000, 5_000_000, 297_500_000_000_000);
  const before = previewView(r, null);
  assert.deepEqual([before.price, before.pct, before.volume, before.amount], [59500, 0.85, 5_000_000, 297_500_000_000]);
  assert.deepEqual([before.change, before.day, before.w52, before.open, before.cap, before.bars, before.at], [null, null, null, null, null, null, null]);
  const p = {
    code: "005930", name: "삼성전자", decimals: 0, currency: "KRW",
    bars: [["2026-12-03", 58500, 59500, 58000, 59000], ["2026-12-04", 59000, 60000, 58500, 59500]],
    w52: { high: { date: "2026-01-02", price: 60500 }, low: { date: "2026-03-02", price: 49500 } },
    shares: 5_000_000_000, amount: { value: 297_500_000_000, date: "2026-12-04" },
    live: { state: "ok", source: "fake", as_of: "2026-12-04T15:30:00+09:00", stale: false, data: {
      price: 61000, at: "2026-12-04T15:30:00+09:00", prev: { date: "2026-12-03", close: 59000 }, change: 2000, change_pct: 3.39,
      bar: { date: "2026-12-04", open: 59000, high: 61000, low: 58500, close: 61000, volume: 5_001_000 },
      in_progress: true, session: null, decimals: 0 } },
  };
  const v = previewView(r, p);
  assert.deepEqual([v.price, v.change, v.pct, v.open, v.volume], [61000, 2000, 3.39, 59000, 5_001_000]);
  assert.deepEqual(v.day, { low: 58500, high: 61000 });
  assert.deepEqual(v.w52.high, { date: "2026-12-04", price: 61000 }); // 서버 52주 ∪ 오늘 봉
  assert.equal(v.cap, 5_000_000_000 * 61000);
  assert.deepEqual(v.bars.at(-1), ["2026-12-04", 59000, 61000, 58500, 61000, null]);
  assert.equal(v.bars.length, 2);
});

test("nextDelayFor: 닫힘인데 다음 상태 시각이 10분 넘게 지남(가짜 시계) → 15초가 아니라 6시간(폴링 0)", () => {
  const REAL = Date.parse("2026-12-09T12:00:00+09:00"); // 실제 시각, 가짜 시계는 12-04에 멈춤
  assert.equal(nextDelayFor(sess("closed", "2026-12-07T08:00:00+09:00"), true, REAL), 6 * 3600_000);
  assert.equal(nextDelayFor(sess("closed", "2026-12-07T08:00:00+09:00"), true, REAL, 5_000), 6 * 3600_000); // 호가 5초도
  assert.equal(nextDelayFor(sess("before", "2026-12-09T11:49:00+09:00"), true, REAL), 6 * 3600_000);
  // 막 지난 시각(서버 장 상태가 바뀌는 중)이면 주기 뒤 다시
  assert.equal(nextDelayFor(sess("closed", "2026-12-09T11:55:00+09:00"), true, REAL), 15_000);
  assert.equal(nextDelayFor(sess("closed", "2026-12-09T11:59:58+09:00"), true, REAL), 15_000);
  // 열림은 시각과 상관없이 주기
  assert.equal(nextDelayFor(sess("regular", "2026-12-07T08:00:00+09:00"), true, REAL), 15_000);
  assert.equal(boardDelay(board("ok", "closed", "2026-12-07T08:00:00+09:00"), REAL), 6 * 3600_000);
  assert.equal(nextDelay({ state: "ok", source: "fake", as_of: null, stale: false,
    data: { session: sess("closed", "2026-12-05T08:00:00+09:00") } }, REAL), 6 * 3600_000);
});

