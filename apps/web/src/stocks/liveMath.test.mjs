// node --test apps/web/src/stocks/liveMath.test.mjs — S11 장 상태 라벨, 한국 시각 글자, 폴링 간격, 지금 값 덧씌우기
import assert from "node:assert/strict";
import { test } from "node:test";
import { clock, isOpen, mergeLive, minuteLabel, minuteTime, nextDelay, phaseLabel } from "./liveMath.ts";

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
