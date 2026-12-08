// node --test apps/web/src/stocks/chartMath.test.mjs — S10a 정보 상자·최고최저 표시, S10c 범위 막대 계산
import assert from "node:assert/strict";
import { test } from "node:test";
import { barChange, barIndexOf, boxLeft, dotRatio } from "./chartMath.ts";

const bar = (d, c) => [d, c, c, c, c, null];

test("전날 대비: 직전 봉 종가 대비, 직전 봉 없으면 null", () => {
  const bars = [bar("2026-11-06", 50500), bar("2026-11-09", 50000), bar("2026-11-10", 50000)];
  assert.deepEqual(barChange(bars, 1, 0), { change: -500, pct: -0.99 });
  assert.deepEqual(barChange(bars, 2, 0), { change: 0, pct: 0 });
  assert.equal(barChange(bars, 0, 0), null);
  const us = [bar("2026-01-02", 160), bar("2026-01-05", 161.25)];
  assert.deepEqual(barChange(us, 1, 2), { change: 1.25, pct: 0.78 });
});

test("주봉 마지막 봉 전날 대비 = 59,500 − 57,000", () => {
  const bars = [bar("2026-11-23", 57000), bar("2026-11-30", 59500)];
  assert.equal(barChange(bars, 1, 0).change, 2500);
});

test("날짜가 든 봉: 그 날짜 이하 마지막 봉, from 앞은 안 봄", () => {
  const bars = [bar("2026-11-02", 1), bar("2026-11-09", 1), bar("2026-11-16", 1)];
  assert.equal(barIndexOf(bars, "2026-11-11"), 1);
  assert.equal(barIndexOf(bars, "2026-11-16"), 2);
  assert.equal(barIndexOf(bars, "2026-11-01"), null);
  assert.equal(barIndexOf(bars, "2026-11-03", 1), null);
});

test("범위 막대 점: (종 − 저)/(고 − 저), 고 = 저면 가운데", () => {
  assert.equal(Number(dotRatio(59500, 58500, 60000).toFixed(3)), 0.667);
  assert.equal(dotRatio(100, 100, 100), 0.5);
  assert.equal(dotRatio(48000, 48000, 62000), 0);
  assert.equal(dotRatio(62000, 48000, 62000), 1);
});

test("상자 자리: 오른쪽 16, 가격 축을 넘으면 왼쪽으로", () => {
  assert.equal(boxLeft(100, 200, 700, 16), 116);
  assert.equal(boxLeft(600, 200, 700, 16), 384);
});
