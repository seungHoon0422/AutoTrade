// node --test apps/web/src/stocks/panelMath.test.mjs — S12 상세 패널: 탭 주소 값, 호가 줄·시각, 동향 숫자 글자
import assert from "node:assert/strict";
import { test } from "node:test";
import { bookClock, bookRows, formatFlowShares, formatQty, formatRate, panelOf, priceTone } from "./panelMath.ts";

test("?panel= → 탭: 모르는 값·없는 탭은 일별 시세", () => {
  const all = ["daily", "book", "flow", "sector"];
  assert.equal(panelOf("book", all), "book");
  assert.equal(panelOf("sector", all), "sector");
  assert.equal(panelOf("sector", ["daily", "book", "flow"]), "daily"); // 섹터 안 속함 → 탭 없음
  assert.equal(panelOf("order", all), "daily");
  assert.equal(panelOf(null, all), "daily");
});

test("호가 줄: 매도 높은→낮은 위, 매수 높은→낮은 아래, 비율은 보이는 단계 최대 기준, 현재가 단계", () => {
  const asks = [{ price: 101, volume: 10 }, { price: 102, volume: 40 }, { price: 103, volume: 400 }];
  const bids = [{ price: 100, volume: 20 }, { price: 99, volume: 5 }, { price: 98, volume: 800 }];
  const all = bookRows(asks, bids, 100);
  assert.deepEqual(all.map((r) => [r.side, r.price]), [["ask", 103], ["ask", 102], ["ask", 101], ["bid", 100], ["bid", 99], ["bid", 98]]);
  assert.equal(all.find((r) => r.price === 98).ratio, 1);
  assert.equal(all.find((r) => r.price === 103).ratio, 0.5);
  assert.deepEqual(all.filter((r) => r.now).map((r) => r.price), [100]);
  // 입문 2+2: 경계 쪽만, 비율도 그 안에서
  const two = bookRows(asks, bids, null, 2);
  assert.deepEqual(two.map((r) => r.price), [102, 101, 100, 99]);
  assert.equal(two.find((r) => r.price === 102).ratio, 1);
  assert.equal(two.some((r) => r.now), false);
  assert.deepEqual(bookRows([], [], 1), []);
  assert.deepEqual(bookRows([{ price: 1, volume: 0 }], [], null).map((r) => r.ratio), [0]);
});

test("호가 시각: 오늘이면 초까지, 아니면 날짜 + 분. 화면 읽기 글자", () => {
  assert.deepEqual(bookClock("2026-12-09T02:35:07Z", "2026-12-09"), { text: "11:35:07", spoken: "11시 35분 7초" });
  assert.deepEqual(bookClock("2026-12-08T06:30:00Z", "2026-12-09"), { text: "12월 8일 15:30", spoken: "12월 8일 15시 30분" });
  assert.equal(bookClock("bad", "2026-12-09"), null);
});

test("가격 색·수량 글자", () => {
  assert.equal(priceTone(101, 100), "up");
  assert.equal(priceTone(99, 100), "down");
  assert.equal(priceTone(100, 100), null);
  assert.equal(priceTone(100, null), null);
  assert.equal(formatQty(1234567), "1,234,567");
  assert.equal(formatQty(0.125), "0.125");
});

test("동향 주식 수: 부호, 넓은 화면 1,000만부터 만 단위, 375는 100만부터 소수 1자리", () => {
  assert.deepEqual(formatFlowShares(67630, false), { text: "+67,630", full: null });
  assert.deepEqual(formatFlowShares(-1234, false), { text: "−1,234", full: null });
  assert.deepEqual(formatFlowShares(0, false), { text: "0", full: null });
  assert.deepEqual(formatFlowShares(16_334_000, false), { text: "+1,633만", full: "+16,334,000" });
  assert.deepEqual(formatFlowShares(16_334_000, true, false), { text: "1,633.4만", full: "16,334,000" });
  assert.deepEqual(formatFlowShares(9_999_999, false, false), { text: "9,999,999", full: null });
  assert.deepEqual(formatFlowShares(-1_000_000, true), { text: "−100.0만", full: "−1,000,000" });
});

test("비율 칸: 소수 2자리 %, 없으면 -", () => {
  assert.equal(formatRate(0.79), "0.79%");
  assert.equal(formatRate(10), "10.00%");
  assert.equal(formatRate(null), "-");
});
