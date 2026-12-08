// node --test apps/web/src/stocks/indicators.test.mjs  (Node 24는 .ts 타입을 지우고 바로 읽는다)
// 공식: docs/steps/S9a.arch.md 6절. 가짜 값 기대치는 따로 쓴 파이썬 계산(Decimal half-up)과 맞춘 것.
import assert from "node:assert/strict";
import { test } from "node:test";
import { bollinger, ema, macd, roundHalfUp, rsi, sma } from "./indicators.ts";

/** 가짜 모드 종가 (D74): base + step × |((i+phase) mod 40) − 20|, 1,320개 */
function fake(base, step, phase) {
  return Array.from({ length: 1320 }, (_, i) => base + step * Math.abs(((i + phase) % 40) - 20));
}
const last = (s) => s[s.length - 1];

test("반올림: 0에서 먼 쪽 half-up, 이진 오차 무시", () => {
  assert.equal(roundHalfUp(168.625, 2), 168.63);
  assert.equal(roundHalfUp(-168.625, 2), -168.63);
  assert.equal(roundHalfUp(54916.666666, 0), 54917);
  assert.equal(roundHalfUp(1.005, 2), 1.01);
  assert.equal(roundHalfUp(0.5, 0), 1);
  assert.equal(roundHalfUp(-0.5, 0), -1);
});

test("이동평균: 짧은 배열 손계산, 모자란 앞부분 null", () => {
  assert.deepEqual(sma([1, 2, 3, 4, 5], 3), [null, null, 2, 3, 4]);
  assert.deepEqual(sma([1, 2], 3), [null, null]);
});

test("볼린저: 가운데 = 이동평균 20, ± 2 × 모표준편차", () => {
  const c = Array.from({ length: 20 }, (_, i) => (i % 2 ? 12 : 8)); // 평균 10, 모표준편차 2
  const b = bollinger(c);
  assert.equal(b.mid[19], 10);
  assert.equal(b.upper[19], 14);
  assert.equal(b.lower[19], 6);
  assert.equal(b.mid[18], null);
});

test("RSI: 첫 값 순번 14, 오르기만 하면 100, 그대로면 50, Wilder", () => {
  const up = Array.from({ length: 16 }, (_, i) => i);
  assert.equal(rsi(up)[13], null);
  assert.equal(rsi(up)[14], 100);
  assert.equal(rsi(new Array(15).fill(7))[14], 50);
  // 14개 +1 뒤 −2: G = 13/14, L = 2/14 → 100 × 13/15
  const c = [...up.slice(0, 15), 12];
  assert.equal(roundHalfUp(rsi(c)[15], 6), roundHalfUp((100 * 13) / 15, 6));
});

test("EMA·MACD: 첫 값 = 단순평균, MACD 25, 시그널 33", () => {
  assert.deepEqual(ema([1, 2, 3, 4], 3), [null, null, 2, 3]); // α = 0.5: 0.5×4 + 0.5×2
  const c = Array.from({ length: 40 }, (_, i) => 100 + i);
  const m = macd(c);
  assert.equal(m.macd[24], null);
  assert.notEqual(m.macd[25], null);
  assert.equal(m.signal[32], null);
  assert.notEqual(m.signal[33], null);
  assert.equal(m.hist[33], m.macd[33] - m.signal[33]);
});

test("가짜 005930 마지막 봉(2026-12-04)", () => {
  const c = fake(50000, 500, 0);
  const r0 = (v) => roundHalfUp(v, 0);
  assert.equal(r0(last(sma(c, 5))), 58500);
  assert.equal(r0(last(sma(c, 20))), 54750);
  assert.equal(r0(last(sma(c, 60))), 54917);
  assert.equal(r0(last(sma(c, 120))), 55000);
  const b = bollinger(c);
  assert.deepEqual([r0(last(b.upper)), r0(last(b.mid)), r0(last(b.lower))], [60516, 54750, 48984]);
  assert.equal(roundHalfUp(last(rsi(c)), 2), 80.07);
  const m = macd(c);
  assert.deepEqual([r0(last(m.macd)), r0(last(m.signal)), r0(last(m.hist))], [1337, 683, 655]);
  assert.equal(r0(sma(c, 20)[c.length - 20]), 54750); // 2026-11-09 봉
});

test("가짜 AAPL 마지막 봉", () => {
  const c = fake(150, 1.25, 12);
  const r2 = (v) => roundHalfUp(v, 2);
  assert.equal(r2(last(sma(c, 20))), 168.63);
  const b = bollinger(c);
  assert.deepEqual([r2(last(b.upper)), r2(last(b.lower))], [176.33, 160.92]);
  assert.equal(r2(last(rsi(c))), 36.06);
  const m = macd(c);
  assert.deepEqual([r2(last(m.macd)), r2(last(m.signal)), r2(last(m.hist))], [0.17, 1.59, -1.42]);
});
