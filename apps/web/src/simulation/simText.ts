/** 모의매매 화면 문구 전부 (docs/steps/S3a.design.md 6절. 본문 판단 기록 링크는 S8 하위 탭으로 대신). "다시 시작"은 S3a에서 뺐다(확정 섹션).
 *  L1e1: 비용 줄·비용 표·조건 표 (docs/steps/L1e.design.md 8절). 값은 그 실행의 저장값만, 비용을 다시 계산하지 않는다 */
import { formatWon } from "../format.ts"; // .ts: node --test가 바로 읽게

export const TEXT = {
  pageTitle: "모의매매",
  loading: "불러오고 있어요",
  error: "서버에 연결하지 못했어요.",
  retry: "다시 시도",
  empty: "에이전트가 아직 없어요.",
  startOnboarding: "진단 시작",

  heading: (year: number, won: string) => `${year}년에 ${won}을 맡겼다면`,
  idleNote: "지금 에이전트 설정 그대로 계산해요.",
  start: "시작",
  /** 실행 한 번 = 다섯 해 계산 (L1e4, D152). 몇 번째 해인지는 서버가 알리지 않아 숫자 없음 */
  running: "다섯 해를 계산하고 있어요. 길면 20초쯤 걸려요.",
  pricesFailed: "시세를 받지 못했어요.",
  /** 최근 결과의 규칙이 지금 규칙과 다를 때 (S6a 흐름 보완) */
  ruleChanged: "규칙이 바뀌었어요. 바뀐 규칙으로는 아직 돌리지 않았어요.",
  /** 계산 조건만 다를 때(v1 포함), 둘 다 다를 때 (L1e.design 14절). 무엇이 바뀌었는지는 말하지 않는다 */
  conditionsChanged: "계산 조건이 바뀌었어요. 바뀐 조건으로는 아직 돌리지 않았어요.",
  bothChanged: "규칙과 계산 조건이 바뀌었어요. 바뀐 뒤로는 아직 돌리지 않았어요.",
  rerun: "돌려 보기",
  /** 저장해 둔 시세가 기록과 다름 (L1e3). 다시 시도 버튼 없음 = 다시 해도 안 풀린다는 뜻 */
  pricesMismatch: "저장해 둔 시세가 맞지 않아 계산을 멈췄어요.",

  ranSuffix: "에 돌렸어요",
  srUp: (won: string, pct: string) => `${won}, ${pct} 늘었어요`,
  srDown: (won: string, pct: string) => `${won}, ${pct} 줄었어요`,
  srFlat: "그대로예요",
  /** 엔진 v1 실행(L1 전): 비용 없이 계산한 결과라 지금 문구 그대로 */
  noteUs: "수수료와 환율은 빼고 계산했어요.",
  noteKr: "수수료는 빼고 계산했어요.",
  /** 엔진 v2 실행인데 비용 합계가 없을 때만 (있으면 안 되는 경우). "0 원"을 만들지 않는다 */
  noteV2Us: "마지막 날 다 팔아 원화로 바꿨다면 거래 비용을 내고 남는 돈이에요.",
  noteV2Kr: "마지막 날 다 팔았다면 거래 비용을 내고 남는 돈이에요.",
  /** 엔진 v2(L1e1): 큰 숫자 아래 비용 합계 한 줄. 홈 카드도 같은 글자 */
  costLineUs: (won: string) => `거래 비용 ${won}을 내고 원화로 남는 돈이에요.`,
  costLineKr: (won: string) => `거래 비용 ${won}을 내고 남는 돈이에요.`,

  /** v1 실행: 지금 글자 그대로 */
  detailsShow: "종목과 규칙 보기",
  detailsHide: "종목과 규칙 접기",
  /** v2 실행: 안에 비용·조건도 있어 이름을 바꿨다 (L1e1) */
  detailsShowV2: "자세히 보기",
  detailsHideV2: "접기",
  symbolsLine: (date: string, n: number) => `${date}에 시가총액이 가장 컸던 ${n}종목이에요.`,
  stoppedOn: (date: string) => `${date}에 손절했어요`,
  heldUntil: (date: string) => `${date}까지 들고 있었어요`,
  /** v2 종목 표 (L1e2): 못 산 종목, 손절 판단만 하고 기간 끝 */
  skippedBudget: "예산이 모자라 못 샀어요",
  skippedNoOpen: "시가가 없어 못 샀어요",
  pendingStop: "손절 전에 기간이 끝났어요",
  ruleBuy: (date: string, pct: number) => `${date}에 종목마다 맡긴 돈의 ${pct}%씩 사고, 나머지는 현금으로 뒀어요.`,
  ruleBuyAll: (date: string, pct: number) => `${date}에 종목마다 맡긴 돈의 ${pct}%씩 샀어요.`,
  /** 엔진 v2(D137·D138): 판단 = 그날 종가, 체결 = 다음 거래일 시가, 정수 주로 예산 안에서 */
  ruleBuyV2: (date: string, pct: number) =>
    `${date} 종가를 보고 다음 거래일 시가에 종목마다 맡긴 돈의 ${pct}% 안에서 1주 단위로 샀어요.`,
  ruleStop: (pct: number) => `산 값보다 ${pct}% 내리면 팔고, 다시 사지 않았어요.`,
  ruleStopV2: (pct: number) => `종가가 산 값보다 ${pct}% 이상 내리면 다음 거래일 시가에 팔고, 다시 사지 않았어요.`,
  locked: "기간과 맡긴 돈은 에이전트가 바꿀 수 없어요.",

  /** 비용 표 (v2) */
  grossPnl: "비용 전 손익",
  costs: "거래 비용",
  netPnl: "비용 뺀 손익",
  endCosts: "마지막 날 들고 있던 종목도 판다고 보고 그 비용까지 넣었어요.",
  /** 조건 표 (v2) */
  period: "기간",
  fxFirst: "시작 환율",
  fxLast: "끝 환율",
  periodValue: (from: string, to: string) => `${from} ~ ${to}`,
  fxValue: (rate: string, day: string) => `${rate} 원 (${day})`,
  fxRuleNoon: "환율은 거래일 전날 뉴욕 정오 값을 썼어요.",
  fxRule: "환율은 거래일 전날 값을 썼어요.",
  excluded: (items: string, particle: string) => `${items}${particle} 넣지 않았어요.`,

  /** 해 고르기 (L1e.design 21절). 버튼 글자 = 해 이름 그대로 */
  yearsLabel: "해",
  yearsFinal: "남는 돈",
  yearsPnl: "손익",
  yearsCosts: "거래 비용",
  /** 해를 이어 읽거나 더하지 않게 하는 한 줄 */
  yearsNote: (won: string) => `해마다 ${won}으로 새로 시작했어요.`,
} as const;

/** 비용 항목 이름 (L1e.design 2절). 순서 = 화면 순서. 미국 매도 규제 비용 = sec_fee + taf 한 줄 */
const COST_ITEMS: Record<string, readonly { label: string; keys: readonly string[] }[]> = {
  kr: [
    { label: "수수료", keys: ["commission"] },
    { label: "거래세", keys: ["tax"] },
  ],
  us: [
    { label: "수수료", keys: ["commission"] },
    { label: "환전 비용", keys: ["fx"] },
    { label: "매도 규제 비용", keys: ["sec_fee", "taf"] },
  ],
};

/** 계산에 넣지 않은 것: guardrails/costs.yaml excluded 키 → 사람 말. 모르는 키는 보이지 않는다 (원문 금지) */
export const EXCLUDED_LABEL: Record<string, string> = {
  slippage: "시가와 실제 체결가의 차이",
  capital_gains_tax: "양도소득세",
  dividends: "배당",
};

/** 환율 시리즈 → 기준 문장. 시리즈 이름은 화면에 안 보인다. 가짜 시세(source fake)는 일반 문장 */
const FX_RULE: Record<string, string> = { fred_dexkous: TEXT.fxRuleNoon };

type Costs = Record<string, number>;

interface CostRun {
  market: string;
  engine_version?: number;
  summary: { costs_krw?: Costs };
}

const isV2 = (run: { engine_version?: number }) => (run.engine_version ?? 1) >= 2;

/** 큰 숫자 아래 비용 합계 한 줄 (v2이고 합계가 있을 때만). 없으면 null */
export function costLineOf(run: CostRun): string | null {
  const costs = run.summary.costs_krw;
  if (!isV2(run) || !costs) return null;
  const won = formatWon(costs.total);
  return run.market === "us" ? TEXT.costLineUs(won) : TEXT.costLineKr(won);
}

/** 비용 표 항목 줄: 시장별 고정 순서, 0원이어도 줄을 그린다. 다 더하면 total */
export function costItemsOf(market: string, costs: Costs): { label: string; won: number }[] {
  return (COST_ITEMS[market] ?? []).map((item) => ({
    label: item.label,
    won: item.keys.reduce((sum, k) => sum + (costs[k] ?? 0), 0),
  }));
}

/** 비용 전 손익 (원, %) = 저장된 gross_final_krw − 맡긴 돈. %는 표시용 비율 하나 */
export function grossPnlOf(gross_final_krw: number, capital_krw: number): { won: number; pct: number } {
  const won = gross_final_krw - capital_krw;
  return { won, pct: (won / capital_krw) * 100 };
}

/** 마지막 글자 받침 → 은/는 */
function topicParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1) - 0xac00;
  return code >= 0 && code <= 11171 && code % 28 !== 0 ? "은" : "는";
}

/** "…은/는 넣지 않았어요." 아는 키가 하나도 없거나 기록이 없으면(L1d 실행) null */
export function excludedLineOf(keys: readonly string[] | null | undefined): string | null {
  const words = (keys ?? []).map((k) => EXCLUDED_LABEL[k]).filter((w): w is string => Boolean(w));
  if (words.length === 0) return null;
  return TEXT.excluded(words.join(", "), topicParticle(words[words.length - 1]));
}

/** 환율 기준 문장 (미국만). fx = Run.fx */
export function fxRuleOf(fx: { source: string; series: string }): string {
  return (fx.source !== "fake" && FX_RULE[fx.series]) || TEXT.fxRule;
}

/** 큰 숫자 아래 안내 한 줄. 엔진 버전이 문구를 고르는 유일한 기준 (D144). v2는 비용 합계 줄 (L1e1) */
export function noteOf(run: { market: string; engine_version?: number; summary?: { costs_krw?: Costs } }): string {
  if (isV2(run)) {
    const line = run.summary ? costLineOf(run as CostRun) : null;
    return line ?? (run.market === "us" ? TEXT.noteV2Us : TEXT.noteV2Kr);
  }
  return run.market === "us" ? TEXT.noteUs : TEXT.noteKr;
}

interface DayRun {
  engine_version?: number;
  period: { start: string };
  first_day?: string;
  universe_as_of?: string | null;
}

/** 실제 첫 거래일. v2는 저장된 일별 자산 첫 날짜, v1은 지금 글자 그대로(구간 시작).
 *  구간 시작은 휴장일일 수 있다(미국 2023-01-02, L1e4b) */
export function firstDayOf(run: DayRun): string {
  return (isV2(run) && run.first_day) || run.period.start;
}

/** 종목을 고른 기준일. v2는 실행 기록의 universe_as_of, v1은 지금 글자 그대로 */
export function symbolsDayOf(run: DayRun): string {
  return (isV2(run) && run.universe_as_of) || run.period.start;
}

interface RuleRun extends DayRun {
  strategy: { position_size_pct: number; max_positions: number };
  trades: readonly { signal_date?: string | null }[];
}

/** 펼치기의 매수 규칙 한 줄. fmt = 날짜 글자 만들기. v2 날짜 = 판단한 날(매수의 signal_date), v1은 기간 첫날 */
export function buyRuleOf(run: RuleRun, fmt: (day: string) => string): string {
  const pct = run.strategy.position_size_pct;
  if ((run.engine_version ?? 1) >= 2) {
    const judged = run.trades.find((t) => t.signal_date)?.signal_date ?? firstDayOf(run);
    return TEXT.ruleBuyV2(fmt(judged), pct);
  }
  const allIn = pct * run.strategy.max_positions >= 100;
  return allIn ? TEXT.ruleBuyAll(fmt(run.period.start), pct) : TEXT.ruleBuy(fmt(run.period.start), pct);
}

interface SymbolRun {
  engine_version?: number;
  evaluated_on: string;
  trades: readonly { code: string; action: string; reason: { why?: string; pending?: unknown } }[];
}

/** 펼치기 종목 표 오른쪽 칸. v2는 그 종목의 trade(skip, end.pending)로 고른다. v1은 손절 / 들고 있었어요 그대로 */
export function symbolLineOf(
  run: SymbolRun,
  sym: { code: string; stopped_on: string | null },
  fmt: (day: string) => string,
): string {
  if (sym.stopped_on) return TEXT.stoppedOn(fmt(sym.stopped_on));
  if (isV2(run)) {
    const mine = run.trades.filter((t) => t.code === sym.code);
    const skip = mine.find((t) => t.action === "skip");
    if (skip) return skip.reason.why === "no_open" ? TEXT.skippedNoOpen : TEXT.skippedBudget;
    if (mine.some((t) => t.action === "end" && t.reason.pending)) return TEXT.pendingStop;
  }
  return TEXT.heldUntil(fmt(run.evaluated_on));
}

export type Stale = "rule" | "conditions" | "both";

/** 최근 결과가 지금과 무엇이 달라졌나 (L1e.design 15절 2). 모의매매 줄·홈 줄·?start=1 자동 실행이 모두 이것만 본다.
 *  규칙 = 그 실행의 규칙 번호 ≠ 지금 번호, 계산 조건 = 서버가 준 same_conditions가 거짓. 같으면 null */
export function staleOf(
  run: { harness_version: number; same_conditions?: boolean },
  agent: { version: number },
): Stale | null {
  const rule = run.harness_version !== agent.version;
  const conditions = run.same_conditions !== true;
  if (rule && conditions) return "both";
  if (rule) return "rule";
  return conditions ? "conditions" : null;
}

/** 모의매매 바뀜 줄 (이유 하나에 줄 하나) */
export const STALE_LINE: Record<Stale, string> = {
  rule: TEXT.ruleChanged,
  conditions: TEXT.conditionsChanged,
  both: TEXT.bothChanged,
};

/** 들어오자마자 한 번 돌리는 주소. 지금 규칙·계산 조건으로 돌린 결과가 있으면 돌리지 않는다 (S8 흐름 다듬기, L1e3) */
export const RUN_NOW_PATH = "/simulation?start=1";

interface BatchRun {
  id: number;
  years?: readonly { run_id: number }[] | null;
}

/** 펼침 key: 같이 계산한 해끼리는 같은 값이라 해를 바꿔도 열림 상태가 남는다. 묶음 없는 실행 = 그 실행 id (L1e.design 22절 4) */
export function batchKeyOf(run: BatchRun): number {
  return run.years?.[0]?.run_id ?? run.id;
}

/** 제안 링크를 맞춰 볼 실행 = 같이 계산한 해의 마지막 해(제안 근거, D150). 묶음 없는 실행 = 그 실행 (22절 5) */
export function proposalRunIdOf(run: BatchRun): number {
  const years = run.years;
  return years && years.length > 0 ? years[years.length - 1].run_id : run.id;
}

interface YearLike {
  run_id: number;
  window: string;
  final_krw: number;
  pnl_krw: number;
  pnl_pct: number;
  costs_total_krw: number;
}

/** 다섯 해 표의 줄: years 한 줄 = 표 한 줄, 해 순 그대로. 더하거나 줄을 늘리지 않는다 (합계·평균 없음, 17절).
 *  손익은 PnlText가 그리도록 원·% 숫자 그대로 둔다 */
export function yearCellsOf(years: readonly YearLike[]) {
  return years.map((y) => ({
    runId: y.run_id,
    year: y.window,
    final: formatWon(y.final_krw),
    pnlWon: y.pnl_krw,
    pnlPct: y.pnl_pct,
    costs: formatWon(y.costs_total_krw),
  }));
}
