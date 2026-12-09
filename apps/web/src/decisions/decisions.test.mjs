// node --test apps/web/src/decisions/decisions.test.mjs — L1e2 판단 기록 v2 값 (L1e.spec L1e2 완료 기준 ①~④)
// 아래 trades = apps/api/tests/l1e_fixture.py(가짜 픽스처, 실제 값 아님) 미국 실행의 서버 저장값
import assert from "node:assert/strict";
import { test } from "node:test";
import { detailOf } from "./decisions.ts";
import { actionOf, noteOf, sentenceOf, TEXT } from "./decisionText.ts";
import { symbolLineOf, TEXT as SIM } from "../simulation/simText.ts";

const z = { commission: 0, fx: 0, sec_fee: 0, taf: 0, total: 0 };
const buyReason = { budget_krw: 1_500_000, entry: "first_day_equal", position_size_pct: 15 };
const TRADES = [
  { date: "2025-01-03", code: "AAPL", action: "buy", price: 100, shares: 10, amount_krw: 1_402_100,
    costs_krw: { commission: 1400, fx: 700, sec_fee: 0, taf: 0, total: 2100 }, fx_rate: 1400, signal_date: "2025-01-02",
    reason: buyReason },
  { date: "2025-01-03", code: "NVDA", action: "buy", price: 50, shares: 21, amount_krw: 1_472_205,
    costs_krw: { commission: 1470, fx: 735, sec_fee: 0, taf: 0, total: 2205 }, fx_rate: 1400, signal_date: "2025-01-02",
    reason: buyReason },
  { date: "2025-01-03", code: "MSFT", action: "buy", price: 200, shares: 5, amount_krw: 1_402_100,
    costs_krw: { commission: 1400, fx: 700, sec_fee: 0, taf: 0, total: 2100 }, fx_rate: 1400, signal_date: "2025-01-02",
    reason: buyReason },
  { date: "2025-01-03", code: "GOOGL", action: "skip", price: 2000, shares: 0, amount_krw: 0, costs_krw: z,
    fx_rate: 1400, signal_date: "2025-01-02", reason: { ...buyReason, why: "budget" } },
  { date: "2025-01-03", code: "AMZN", action: "skip", price: 1071, shares: 0, amount_krw: 0, costs_krw: z,
    fx_rate: 1400, signal_date: "2025-01-02", reason: { ...buyReason, why: "budget" } },
  { date: "2025-01-07", code: "NVDA", action: "stop", price: 44, shares: 21, amount_krw: 1_282_391,
    costs_krw: { commission: 1285, fx: 643, sec_fee: 36, taf: 5, total: 1969 }, fx_rate: 1390, signal_date: "2025-01-06",
    reason: { entry_price: 50, signal_close: 45, stop_loss_pct: 10, threshold: 45 } },
  { date: "2025-01-08", code: "AAPL", action: "end", price: 120, shares: 10, amount_krw: 1_701_393,
    costs_krw: { commission: 1704, fx: 852, sec_fee: 48, taf: 3, total: 2607 }, fx_rate: 1420, signal_date: null,
    reason: {} },
  { date: "2025-01-08", code: "MSFT", action: "end", price: 178, shares: 5, amount_krw: 1_261_866,
    costs_krw: { commission: 1264, fx: 632, sec_fee: 36, taf: 2, total: 1934 }, fx_rate: 1420, signal_date: null,
    reason: { pending: { action: "stop", signal_close: 178, signal_date: "2025-01-08" } } },
  { date: "2025-01-08", code: "META", action: "skip", price: null, shares: 0, amount_krw: 0, costs_krw: z,
    fx_rate: null, signal_date: "2025-01-02", reason: { ...buyReason, why: "no_open" } },
];
const RUN = { market: "us", engine_version: 2, evaluated_on: "2025-01-08", trades: TRADES,
  summary: { costs_krw: { commission: 8523, fx: 4262, sec_fee: 120, taf: 10, total: 12_915 } } };
const fmt = (iso) => { const [, m, d] = iso.split("-").map(Number); return `${m}월 ${d}일`; };
const [, , , BUDGET, COSTLY, STOP, END, PENDING, NO_OPEN] = TRADES;

test("① 못 산 줄: 0원·빈 동사 없음, 이유 두 가지가 다르게", () => {
  for (const t of [BUDGET, COSTLY, NO_OPEN]) assert.equal(actionOf(t), "못 샀어요");
  assert.equal(TEXT.skipWhy[BUDGET.reason.why], "예산이 모자랐어요");
  assert.equal(TEXT.skipWhy[NO_OPEN.reason.why], "시가가 없었어요");
  assert.equal(sentenceOf(RUN, BUDGET, fmt), "예산으로는 1주도 살 수 없었어요.");
  assert.equal(sentenceOf(RUN, COSTLY, fmt), "1주 값에 비용까지 더하면 예산을 넘었어요.");
  assert.equal(sentenceOf(RUN, NO_OPEN, fmt), "1월 8일까지 시가가 없어서 사지 못했어요.");
  // 예산·1주 값 두 숫자 (원화), 미국은 시가(달러)와 환율도
  assert.deepEqual(detailOf(TRADES, BUDGET, true), {
    budget: 1_500_000, open: 2000, openDate: "2025-01-03", fxRate: 1400, oneShareKrw: 2_800_000,
  });
  assert.equal(detailOf(TRADES, COSTLY, true).oneShareKrw, 1_499_400);
  assert.deepEqual(detailOf(TRADES, NO_OPEN, true), { budget: 1_500_000 }); // 손익 없음
});

test("② 손절: 판단 종가와 체결가가 각자 칸에 (갭 45/44)", () => {
  const d = detailOf(TRADES, STOP, true);
  assert.equal(d.close, 45);
  assert.equal(d.closeDate, "2025-01-06");
  assert.equal(d.sold, 44);
  assert.equal(d.entry, 50);
  assert.equal(d.shares, 21);
  assert.equal(d.fxRate, 1390);
  assert.equal(d.pnlKrw, 1_282_391 - 1_472_205);
  assert.equal(sentenceOf(RUN, STOP, fmt), "1월 6일 종가가 산 값보다 10% 이상 내려서 이날 시가에 팔았어요.");
});

test("③ 못 팔았어요와 종목 표 상태", () => {
  assert.equal(actionOf(PENDING), "못 팔았어요");
  assert.equal(actionOf(END), "들고 있었어요");
  assert.equal(sentenceOf(RUN, PENDING, fmt), "1월 8일 종가로 손절 조건이 됐지만 기간이 끝나 팔지 못했어요.");
  const p = detailOf(TRADES, PENDING, true);
  assert.equal(p.close, 178);
  assert.equal(p.closeDate, "2025-01-08");
  assert.equal(p.entry, 200);
  const line = (code, stopped_on = null) => symbolLineOf(RUN, { code, stopped_on }, fmt);
  assert.equal(line("AAPL"), "1월 8일까지 들고 있었어요");
  assert.equal(line("NVDA", "2025-01-07"), "1월 7일에 손절했어요");
  assert.equal(line("MSFT"), "손절 전에 기간이 끝났어요");
  assert.equal(line("GOOGL"), "예산이 모자라 못 샀어요");
  assert.equal(line("META"), "시가가 없어 못 샀어요");
  // v1은 지금 그대로 (못 산 종목이 없다)
  const v1 = { engine_version: 1, evaluated_on: "2025-01-08", trades: [] };
  assert.equal(symbolLineOf(v1, { code: "X", stopped_on: null }, fmt), SIM.heldUntil("1월 8일"));
});

test("④ 건별 비용 합 = 목록 아래 합계 = 모의매매 합계", () => {
  const cells = TRADES.filter((t) => t.action !== "skip").reduce((s, t) => s + t.costs_krw.total, 0);
  assert.equal(cells, RUN.summary.costs_krw.total);
  assert.equal(noteOf(RUN), "거래 비용은 모두 1만 2,915 원이에요.");
  assert.equal(TEXT.costCell("2,100 원"), "비용 2,100 원");
  assert.equal(noteOf({ market: "kr", engine_version: 1 }), TEXT.noteKr); // v1 그대로
  // 가짜 정답(미국 숙련·공격) 합계 줄
  assert.equal(noteOf({ market: "us", engine_version: 2, summary: { costs_krw: { total: 26_473 } } }),
    "거래 비용은 모두 2만 6,473 원이에요.");
});

test("v2 산 건·들고 있었어요: 주 수·환율·비용, 판단일 문장", () => {
  const d = detailOf(TRADES, TRADES[0], true);
  assert.deepEqual(d, { entry: 100, shares: 10, fxRate: 1400, costs: TRADES[0].costs_krw });
  assert.equal(sentenceOf(RUN, TRADES[0], fmt), "1월 2일 종가를 보고 이날 시가에 맡긴 돈의 15% 안에서 샀어요.");
  const e = detailOf(TRADES, END, true);
  assert.equal(e.close, 120);
  assert.equal(e.closeDate, undefined); // "그날 종가"
  assert.equal(e.pnlKrw, 1_701_393 - 1_402_100);
  // v1 detailOf는 v2 칸이 없다
  assert.deepEqual(Object.keys(detailOf(TRADES, END)).sort(), ["close", "entry", "pnlKrw"]);
});
