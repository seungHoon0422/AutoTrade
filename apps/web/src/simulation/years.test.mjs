// node --test apps/web/src/simulation/years.test.mjs — L1e4b 해 고르기·다섯 해 표 (L1e.design 16~22절)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { formatSignedPct, formatSignedWon, formatWon } from "../format.ts";
import { TEXT as HISTORY_TEXT } from "../agent/historyText.ts";
import { batchKeyOf, buyRuleOf, firstDayOf, proposalRunIdOf, symbolsDayOf, TEXT, yearCellsOf } from "./simText.ts";

// 가짜 모드 정답 (L1e4.arch 8절, 서버 저장값 그대로). run_id는 묶음 안에서 해 순
const US_YEARS = [
  { run_id: 41, window: "2021", final_krw: 10_907_569, pnl_krw: 907_569, pnl_pct: 9.08, costs_total_krw: 27_841 },
  { run_id: 42, window: "2022", final_krw: 9_029_942, pnl_krw: -970_058, pnl_pct: -9.7, costs_total_krw: 25_058 },
  { run_id: 43, window: "2023", final_krw: 9_969_868, pnl_krw: -30_132, pnl_pct: -0.3, costs_total_krw: 26_212 },
  { run_id: 44, window: "2024", final_krw: 10_062_294, pnl_krw: 62_294, pnl_pct: 0.62, costs_total_krw: 26_546 },
  { run_id: 45, window: "2025", final_krw: 10_083_427, pnl_krw: 83_427, pnl_pct: 0.83, costs_total_krw: 26_473 },
];
const KR_2025 = { run_id: 50, window: "2025", final_krw: 9_145_329, pnl_krw: -854_671, pnl_pct: -8.55, costs_total_krw: 14_815 };

test("다섯 해 표: 줄 수 = years 수, 해 순 그대로, 값 = 가짜 정답", () => {
  const cells = yearCellsOf(US_YEARS);
  assert.equal(cells.length, US_YEARS.length);
  assert.deepEqual(cells.map((c) => c.year), ["2021", "2022", "2023", "2024", "2025"]);
  assert.deepEqual(cells.map((c) => c.runId), [41, 42, 43, 44, 45]);
  assert.equal(cells[0].final, "1,090만 7,569 원");
  assert.equal(formatSignedWon(cells[0].pnlWon), "+90만 7,569 원");
  assert.equal(formatSignedPct(cells[0].pnlPct), "+9.08%");
  assert.equal(cells[0].costs, "2만 7,841 원");
  assert.equal(formatSignedWon(cells[1].pnlWon), "−97만 58 원");
  assert.equal(formatSignedPct(cells[1].pnlPct), "−9.70%");
  assert.equal(cells[4].final, "1,008만 3,427 원");
  assert.equal(cells[4].costs, "2만 6,473 원");
  const kr = yearCellsOf([KR_2025]);
  assert.equal(kr.length, 1); // 개수를 5로 박지 않는다
  assert.equal(kr[0].final, "914만 5,329 원");
  assert.equal(kr[0].costs, "1만 4,815 원");
});

test("다섯 해 표: 합계·평균 줄 없음 (tfoot 0, 줄을 만드는 곳은 years.map 하나)", () => {
  const src = readFileSync(new URL("./SimDetails.tsx", import.meta.url), "utf8");
  const table = src.slice(src.indexOf("function YearsTable"), src.indexOf("function CostTable"));
  assert.ok(table.length > 0);
  assert.equal(/<tfoot/.test(table), false);
  assert.equal((table.match(/<tr\b/g) ?? []).length, 2); // thead 한 줄 + years 한 줄씩
  assert.equal((table.match(/yearCellsOf\(years\)\.map/g) ?? []).length, 1);
  for (const word of ["평균", "합계", "모두 더하면", "구간", "묶음"]) {
    for (const value of Object.values(TEXT)) {
      if (typeof value === "string") assert.equal(value.includes(word), false, `${word} in ${value}`);
    }
  }
});

test("표 아래 한 줄·계산 중 줄 = 확정 문구 (21절)", () => {
  assert.equal(TEXT.yearsNote(formatWon(10_000_000)), "해마다 1,000만 원으로 새로 시작했어요.");
  assert.equal(TEXT.running, "다섯 해를 계산하고 있어요. 길면 20초쯤 걸려요.");
  assert.equal(HISTORY_TEXT.running, TEXT.running); // 변경 이력도 같은 POST
  assert.equal(TEXT.yearsLabel, "해");
  assert.deepEqual([TEXT.yearsFinal, TEXT.yearsPnl, TEXT.yearsCosts], ["남는 돈", "손익", "거래 비용"]);
});

test("펼침 key·제안 링크 실행: 묶음이면 묶음 기준, 없으면 그 실행 (22절 4·5)", () => {
  for (const id of [41, 43, 45]) {
    const run = { id, years: US_YEARS };
    assert.equal(batchKeyOf(run), 41); // 해를 바꿔도 같은 key = 펼침 유지
    assert.equal(proposalRunIdOf(run), 45); // 2021을 보는 동안에도 2025(제안 근거)
  }
  assert.equal(batchKeyOf({ id: 7, years: null }), 7);
  assert.equal(proposalRunIdOf({ id: 7, years: null }), 7);
  assert.equal(batchKeyOf({ id: 7 }), 7);
});

test("날짜: v2는 실제 첫 거래일·종목 기준일(미국 2023 = 1월 3일), v1은 지금 글자 그대로 (QA 반려 2)", () => {
  const us2023 = {
    engine_version: 2, period: { start: "2023-01-02" }, first_day: "2023-01-03", universe_as_of: "2023-01-03",
    strategy: { position_size_pct: 30, max_positions: 3 }, trades: [],
  };
  assert.equal(firstDayOf(us2023), "2023-01-03");
  assert.equal(symbolsDayOf(us2023), "2023-01-03");
  assert.ok(buyRuleOf(us2023, (d) => d).startsWith("2023-01-03 종가를 보고")); // 매수가 없을 때 대신 쓰는 날도 첫 거래일
  const v1 = { engine_version: 1, period: { start: "2025-01-02" }, first_day: "2025-01-03", universe_as_of: "2025-01-03" };
  assert.equal(firstDayOf(v1), "2025-01-02");
  assert.equal(symbolsDayOf(v1), "2025-01-02");
  const old = { engine_version: 2, period: { start: "2025-01-02" } }; // 칸이 없는 응답
  assert.equal(firstDayOf(old), "2025-01-02");
  assert.equal(symbolsDayOf(old), "2025-01-02");
});
