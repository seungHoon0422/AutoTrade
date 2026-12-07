// node --test apps/web/src/proposals/compare.test.mjs  (Node 24는 .ts 타입을 지우고 바로 읽는다)
import assert from "node:assert/strict";
import { test } from "node:test";
import { capitalOf, shortfall } from "./compare.ts";

const now = { final_krw: 10_030_000, pnl_krw: 30_000 };

test("바꾸면이 낮으면 차이", () => {
  assert.equal(shortfall(now, { final_krw: 9_730_000, pnl_krw: -270_000 }), 300_000);
});

test("같거나 높으면 차이 줄 없음", () => {
  assert.equal(shortfall(now, { final_krw: 10_030_000, pnl_krw: 30_000 }), null);
  assert.equal(shortfall(now, { final_krw: 10_230_000, pnl_krw: 230_000 }), null);
});

test("맡긴 돈", () => {
  assert.equal(capitalOf(now), 10_000_000);
});
