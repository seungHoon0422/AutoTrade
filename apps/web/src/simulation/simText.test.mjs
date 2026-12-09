// node --test apps/web/src/simulation/simText.test.mjs — L1e1 비용 줄·비용 표·조건 문구 (L1e.design 1·2·8·10절), L1e3 바뀜 줄 (11·14·15절)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  costItemsOf,
  costLineOf,
  EXCLUDED_LABEL,
  excludedLineOf,
  fxRuleOf,
  grossPnlOf,
  noteOf,
  STALE_LINE,
  staleOf,
  TEXT,
} from "./simText.ts";

// 가짜 모드 정답 (L1d.arch 10절, 서버 저장값 그대로)
const US = {
  market: "us",
  engine_version: 2,
  capital_krw: 10_000_000,
  summary: {
    final_krw: 10_083_427, pnl_krw: 83_427, pnl_pct: 0.83, gross_final_krw: 10_109_900,
    costs_krw: { commission: 17_472, fx: 8_737, sec_fee: 246, taf: 18, total: 26_473 },
  },
};
const KR = {
  market: "kr",
  engine_version: 2,
  capital_krw: 10_000_000,
  summary: {
    final_krw: 9_145_329, pnl_krw: -854_671, pnl_pct: -8.55, gross_final_krw: 9_160_144,
    costs_krw: { commission: 2_575, tax: 12_240, total: 14_815 },
  },
};

test("결과 블록·홈 카드 비용 줄 = 가짜 정답", () => {
  assert.equal(costLineOf(US), "거래 비용 2만 6,473 원을 내고 원화로 남는 돈이에요.");
  assert.equal(costLineOf(KR), "거래 비용 1만 4,815 원을 내고 남는 돈이에요.");
  assert.equal(noteOf(US), costLineOf(US));
  assert.equal(noteOf(KR), costLineOf(KR));
});

test("항목 합 = 합계, 비용 전 − 비용 = 비용 뺀 (원 오차 0)", () => {
  for (const run of [US, KR]) {
    const { costs_krw, gross_final_krw, final_krw, pnl_krw } = run.summary;
    const items = costItemsOf(run.market, costs_krw);
    assert.equal(items.reduce((s, i) => s + i.won, 0), costs_krw.total);
    assert.equal(gross_final_krw - costs_krw.total, final_krw);
    const gross = grossPnlOf(gross_final_krw, run.capital_krw);
    assert.equal(gross.won - costs_krw.total, pnl_krw);
  }
  assert.deepEqual(costItemsOf("us", US.summary.costs_krw), [
    { label: "수수료", won: 17_472 },
    { label: "환전 비용", won: 8_737 },
    { label: "매도 규제 비용", won: 264 },
  ]);
  assert.deepEqual(costItemsOf("kr", KR.summary.costs_krw), [
    { label: "수수료", won: 2_575 },
    { label: "거래세", won: 12_240 },
  ]);
  assert.equal(grossPnlOf(10_109_900, 10_000_000).won, 109_900);
  assert.equal(grossPnlOf(9_160_144, 10_000_000).pct.toFixed(2), "-8.40");
  // 0원 항목도 줄을 그린다
  assert.equal(costItemsOf("kr", { commission: 0, tax: 0, total: 0 }).length, 2);
});

test("국내엔 환율·원화 말이 없다", () => {
  const lines = [costLineOf(KR), noteOf(KR), ...costItemsOf("kr", KR.summary.costs_krw).map((i) => i.label)];
  for (const line of lines) assert.doesNotMatch(line, /환율|원화|환전/, line);
});

test("v1 실행은 지금 줄 그대로, 비용 줄 없음", () => {
  for (const market of ["kr", "us"]) {
    const run = { market, engine_version: 1, summary: { final_krw: 10_030_000, pnl_krw: 30_000, pnl_pct: 0.3 } };
    assert.equal(costLineOf(run), null);
    assert.equal(noteOf(run), market === "us" ? TEXT.noteUs : TEXT.noteKr);
  }
  // v2인데 합계가 없으면(있으면 안 됨) L1d 문구, "0 원" 아님
  assert.equal(noteOf({ market: "us", engine_version: 2, summary: {} }), TEXT.noteV2Us);
});

test("넣지 않은 것: 사람 말 + 받침 조사, 모르는 키는 숨김, 기록 없으면 줄 없음", () => {
  assert.equal(
    excludedLineOf(["slippage", "capital_gains_tax", "dividends"]),
    "시가와 실제 체결가의 차이, 양도소득세, 배당은 넣지 않았어요.",
  );
  assert.equal(excludedLineOf(["slippage"]), "시가와 실제 체결가의 차이는 넣지 않았어요.");
  assert.equal(excludedLineOf(["unknown_key", "dividends"]), "배당은 넣지 않았어요.");
  assert.equal(excludedLineOf(["unknown_key"]), null);
  assert.equal(excludedLineOf(null), null);
  assert.equal(excludedLineOf(undefined), null);
});

test("guardrails/costs.yaml excluded 키가 모두 말 표에 있다", () => {
  const yaml = readFileSync(new URL("../../../../guardrails/costs.yaml", import.meta.url), "utf8");
  const block = yaml.split(/^excluded:\s*$/m)[1];
  const keys = [...block.matchAll(/^\s+-\s+([a-z_]+)/gm)].map((m) => m[1]);
  assert.ok(keys.length > 0);
  for (const k of keys) assert.ok(EXCLUDED_LABEL[k], k);
});

test("환율 기준 문장: 시리즈 이름이 화면에 안 나온다", () => {
  assert.equal(fxRuleOf({ source: "fdr", series: "fred_dexkous" }), "환율은 거래일 전날 뉴욕 정오 값을 썼어요.");
  assert.equal(fxRuleOf({ source: "fdr", series: "fdr" }), "환율은 거래일 전날 값을 썼어요.");
  assert.equal(fxRuleOf({ source: "fake", series: "fred_dexkous" }), "환율은 거래일 전날 값을 썼어요.");
  for (const line of [TEXT.fxRuleNoon, TEXT.fxRule]) assert.doesNotMatch(line, /fred|fdr|dexkous/i);
});

test("문구 규칙: 가운뎃점 없음, 문장은 해요체, bp·영어 키 없음", () => {
  const sentences = [
    costLineOf(US), costLineOf(KR), TEXT.endCosts, TEXT.ruleStopV2(10), TEXT.fxRuleNoon, TEXT.fxRule,
    excludedLineOf(["slippage", "capital_gains_tax", "dividends"]),
  ];
  for (const line of sentences) {
    assert.doesNotMatch(line, /·|bp|[a-z_]{3,}/, line);
    assert.match(line, /요\.$/, line);
  }
  const labels = [TEXT.grossPnl, TEXT.costs, TEXT.netPnl, TEXT.period, TEXT.fxFirst, TEXT.fxLast,
    TEXT.detailsShowV2, TEXT.detailsHideV2, ...Object.values(EXCLUDED_LABEL)];
  for (const l of labels) assert.doesNotMatch(l, /·|[a-z]/, l);
  assert.equal(TEXT.ruleStopV2(10), "종가가 산 값보다 10% 이상 내리면 다음 거래일 시가에 팔고, 다시 사지 않았어요.");
  assert.equal(TEXT.fxValue("1,400.00", "1월 2일"), "1,400.00 원 (1월 2일)");
  assert.equal(TEXT.periodValue("1월 2일", "1월 8일"), "1월 2일 ~ 1월 8일");
});

// ---- L1e3 바뀜 이유 (L1e.design 11·14·15절) ----

test("staleOf: 규칙만 / 계산 조건만 / 둘 다 / 같음", () => {
  const agent = { version: 2 };
  assert.equal(staleOf({ harness_version: 2, same_conditions: true }, agent), null);
  assert.equal(staleOf({ harness_version: 1, same_conditions: true }, agent), "rule");
  assert.equal(staleOf({ harness_version: 2, same_conditions: false }, agent), "conditions");
  assert.equal(staleOf({ harness_version: 1, same_conditions: false }, agent), "both");
  assert.equal(staleOf({ harness_version: 2 }, agent), "conditions"); // 값이 없으면 같다고 보지 않는다
});

test("바뀜 줄 문구 = 디자인 14절, 규칙만은 S6a 글자 그대로", () => {
  assert.equal(STALE_LINE.rule, "규칙이 바뀌었어요. 바뀐 규칙으로는 아직 돌리지 않았어요.");
  assert.equal(STALE_LINE.conditions, "계산 조건이 바뀌었어요. 바뀐 조건으로는 아직 돌리지 않았어요.");
  assert.equal(STALE_LINE.both, "규칙과 계산 조건이 바뀌었어요. 바뀐 뒤로는 아직 돌리지 않았어요.");
  assert.equal(TEXT.pricesMismatch, "저장해 둔 시세가 맞지 않아 계산을 멈췄어요.");
  assert.equal(TEXT.rerun, "돌려 보기");
  for (const line of [...Object.values(STALE_LINE), TEXT.pricesMismatch]) {
    assert.doesNotMatch(line, /·|[A-Za-z]|캐시|지문|키|엔진|버전/, line);
    assert.match(line, /요\.$/, line);
  }
});
