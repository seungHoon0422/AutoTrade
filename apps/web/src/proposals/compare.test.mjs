// node --test apps/web/src/proposals/compare.test.mjs  (Node 24는 .ts 타입을 지우고 바로 읽는다)
import assert from "node:assert/strict";
import { test } from "node:test";
import { capitalOf, shortfall } from "./compare.ts";

const now = { final_krw: 10_083_427, pnl_krw: 83_427 }; // L1d 가짜 정답 (미국 숙련·공격)

test("바꾸면이 낮으면 차이", () => {
  assert.equal(shortfall(now, { final_krw: 9_842_297, pnl_krw: -157_703 }), 241_130);
});

test("같거나 높으면 차이 줄 없음", () => {
  assert.equal(shortfall(now, { final_krw: 10_083_427, pnl_krw: 83_427 }), null);
  assert.equal(shortfall(now, { final_krw: 10_283_427, pnl_krw: 283_427 }), null);
});

test("맡긴 돈", () => {
  assert.equal(capitalOf(now), 10_000_000);
});
