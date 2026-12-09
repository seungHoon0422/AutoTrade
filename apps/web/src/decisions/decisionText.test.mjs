// node --test apps/web/src/decisions/decisionText.test.mjs — L1d arch 11절 #21: v2 실행에 틀린 문구가 안 나온다
import assert from "node:assert/strict";
import { test } from "node:test";
import { actionOf, closeLabelOf, noteOf, oneShareKrw, sentenceOf, TEXT } from "./decisionText.ts";
import { buyRuleOf, noteOf as simNoteOf, TEXT as SIM } from "../simulation/simText.ts";
import { detailOf } from "./decisions.ts";

const BANNED = [/종가로 (샀|팔았)/, /빼고 계산/];
const fmtDay = (iso) => { const [, m, d] = iso.split("-").map(Number); return `${m}월 ${d}일`; };
const BUY = { action: "buy", signal_date: "2025-01-02", reason: { entry: "first_day_equal", position_size_pct: 30 } };
const STOP = { action: "stop", signal_date: "2025-01-06",
  reason: { entry_price: 50, stop_loss_pct: 10, threshold: 45, signal_close: 45 } };
const END = { action: "end", reason: {} };

function shown(run) {
  return [noteOf(run), simNoteOf(run), ...[BUY, STOP, END].map((t) => sentenceOf(run, t)), closeLabelOf(undefined)];
}

test("v2 실행엔 종가 체결·비용 제외 문구가 없다", () => {
  for (const market of ["kr", "us"]) {
    const lines = shown({ market, engine_version: 2 });
    for (const line of lines) for (const re of BANNED) assert.doesNotMatch(line, re, line);
  }
  // L1e2: 판단한 날이 문장에, "이날" = 목록 줄 날짜(체결일)
  assert.equal(sentenceOf({ market: "us", engine_version: 2 }, BUY, fmtDay),
    "1월 2일 종가를 보고 이날 시가에 맡긴 돈의 30% 안에서 샀어요.");
  assert.equal(sentenceOf({ market: "us", engine_version: 2 }, STOP, fmtDay),
    "1월 6일 종가가 산 값보다 10% 이상 내려서 이날 시가에 팔았어요.");
  assert.equal(sentenceOf({ market: "us", engine_version: 2 }, END), "마지막 날 종가에 판다고 보고 비용을 뺀 값이에요.");
  assert.equal(closeLabelOf("2025-01-06", fmtDay), "1월 6일 종가");
  assert.equal(closeLabelOf(undefined), "그날 종가");
});

test("v1 실행은 지금 문구 그대로", () => {
  for (const market of ["kr", "us"]) {
    const run = { market, engine_version: 1 };
    assert.equal(noteOf(run), market === "us" ? TEXT.noteUs : TEXT.noteKr);
    assert.equal(simNoteOf(run), market === "us" ? SIM.noteUs : SIM.noteKr);
    assert.equal(sentenceOf(run, BUY), "기간 첫날 종가로 맡긴 돈의 30%만큼 샀어요.");
    assert.equal(sentenceOf(run, STOP), "산 값보다 10% 이상 내려서 그날 종가로 팔았어요.");
    assert.equal(sentenceOf(run, END), "팔지 않고 마지막 날 종가로 값만 매겼어요.");
    assert.equal(actionOf(END), "들고 있었어요");
  }
  assert.equal(noteOf({ market: "kr" }), TEXT.noteKr); // engine_version 없는 응답 = v1
});

test("문구 규칙: 가운뎃점·명사형 종결 없음, 해요체", () => {
  const all = [TEXT.noteV2Us, TEXT.noteV2Kr, SIM.noteV2Us, SIM.noteV2Kr, TEXT.buyV2("1월 2일", 30),
    TEXT.stopV2("1월 6일", 10), TEXT.endV2, TEXT.pendingV2("1월 8일"), TEXT.skipBudget, TEXT.skipBudgetCosts,
    TEXT.skipNoOpen("1월 8일"), TEXT.noteV2Total("2만 6,473 원")];
  for (const line of all) {
    assert.doesNotMatch(line, /·/);
    assert.match(line, /요\.$/);
  }
  // 목록·표 칸의 짧은 말: 해요체, 마침표 없음
  const cells = [...Object.values(TEXT.skipWhy), SIM.skippedBudget, SIM.skippedNoOpen, SIM.pendingStop,
    TEXT.pendingAction, TEXT.action.skip];
  for (const cell of cells) assert.match(cell, /^[^·a-z]+요$/, cell);
});

test("손절 종가 칸 = 판단한 날 종가 (v2), 없으면 price (v1)", () => {
  const buy = { date: "2025-01-03", code: "B", action: "buy", price: 50, shares: 42, amount_krw: 2944410, reason: {} };
  const v2 = { date: "2025-01-07", code: "B", action: "stop", price: 44, shares: 42, amount_krw: 2564784,
    reason: { entry_price: 50, stop_loss_pct: 10, threshold: 45, signal_close: 45 } };
  assert.equal(detailOf([buy, v2], v2).close, 45);
  const v1 = { ...v2, price: 45, reason: { entry_price: 50, stop_loss_pct: 10, threshold: 45 } };
  assert.equal(detailOf([buy, v1], v1).close, 45);
  assert.equal(detailOf([buy, v2], v2).pnlKrw, 2564784 - 2944410);
});

test("모의매매 매수 규칙 줄: v2 = 판단한 날 종가 → 다음 거래일 시가, 1주 단위, v1 그대로", () => {
  const fmt = (d) => d;
  const base = { period: { start: "2025-01-02" }, strategy: { position_size_pct: 30, max_positions: 3 } };
  const v2 = { ...base, engine_version: 2, trades: [{ signal_date: "2025-01-02" }] };
  const line = buyRuleOf(v2, fmt);
  assert.equal(line, "2025-01-02 종가를 보고 다음 거래일 시가에 종목마다 맡긴 돈의 30% 안에서 1주 단위로 샀어요.");
  assert.doesNotMatch(line, /·/);
  assert.equal(buyRuleOf({ ...base, engine_version: 1, trades: [] }, fmt), SIM.ruleBuy("2025-01-02", 30));
  const allIn = { ...base, strategy: { position_size_pct: 50, max_positions: 2 }, trades: [] };
  assert.equal(buyRuleOf(allIn, fmt), SIM.ruleBuyAll("2025-01-02", 50));
});
