/** 모의매매 화면 문구 전부 (docs/steps/S3a.design.md 6절. 본문 판단 기록 링크는 S8 하위 탭으로 대신). "다시 시작"은 S3a에서 뺐다(확정 섹션). */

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
  running: "시세를 받고 있어요",
  pricesFailed: "시세를 받지 못했어요.",
  /** 최근 결과의 규칙이 지금 규칙과 다를 때 (S6a 흐름 보완) */
  ruleChanged: "규칙이 바뀌었어요. 바뀐 규칙으로는 아직 돌리지 않았어요.",
  rerun: "돌려 보기",

  ranSuffix: "에 돌렸어요",
  srUp: (won: string, pct: string) => `${won}, ${pct} 늘었어요`,
  srDown: (won: string, pct: string) => `${won}, ${pct} 줄었어요`,
  srFlat: "그대로예요",
  /** 엔진 v1 실행(L1 전): 비용 없이 계산한 결과라 지금 문구 그대로 */
  noteUs: "수수료와 환율은 빼고 계산했어요.",
  noteKr: "수수료는 빼고 계산했어요.",
  /** 엔진 v2 실행(L1d): 큰 숫자 = 마지막 날 다 팔면 손에 쥐는 돈 (D141). 비용 합계 줄은 L1e */
  noteV2Us: "마지막 날 다 팔아 원화로 바꿨다면 거래 비용을 내고 남는 돈이에요.",
  noteV2Kr: "마지막 날 다 팔았다면 거래 비용을 내고 남는 돈이에요.",

  detailsShow: "종목과 규칙 보기",
  detailsHide: "종목과 규칙 접기",
  symbolsLine: (date: string, n: number) => `${date}에 시가총액이 가장 컸던 ${n}종목이에요.`,
  stoppedOn: (date: string) => `${date}에 손절했어요`,
  heldUntil: (date: string) => `${date}까지 들고 있었어요`,
  ruleBuy: (date: string, pct: number) => `${date}에 종목마다 맡긴 돈의 ${pct}%씩 사고, 나머지는 현금으로 뒀어요.`,
  ruleBuyAll: (date: string, pct: number) => `${date}에 종목마다 맡긴 돈의 ${pct}%씩 샀어요.`,
  /** 엔진 v2(D137·D138): 판단 = 그날 종가, 체결 = 다음 거래일 시가, 정수 주로 예산 안에서 */
  ruleBuyV2: (date: string, pct: number) =>
    `${date} 종가를 보고 다음 거래일 시가에 종목마다 맡긴 돈의 ${pct}% 안에서 1주 단위로 샀어요.`,
  ruleStop: (pct: number) => `산 값보다 ${pct}% 내리면 팔고, 다시 사지 않았어요.`,
  locked: "기간과 맡긴 돈은 에이전트가 바꿀 수 없어요.",
} as const;

/** 큰 숫자 아래 안내 한 줄. 엔진 버전이 문구를 고르는 유일한 기준 (D144) */
export function noteOf(run: { market: string; engine_version?: number }): string {
  if ((run.engine_version ?? 1) >= 2) return run.market === "us" ? TEXT.noteV2Us : TEXT.noteV2Kr;
  return run.market === "us" ? TEXT.noteUs : TEXT.noteKr;
}

interface RuleRun {
  engine_version?: number;
  period: { start: string };
  strategy: { position_size_pct: number; max_positions: number };
  trades: readonly { signal_date?: string | null }[];
}

/** 펼치기의 매수 규칙 한 줄. fmt = 날짜 글자 만들기. v2 날짜 = 판단한 날(매수의 signal_date), v1은 기간 첫날 */
export function buyRuleOf(run: RuleRun, fmt: (day: string) => string): string {
  const pct = run.strategy.position_size_pct;
  if ((run.engine_version ?? 1) >= 2) {
    const judged = run.trades.find((t) => t.signal_date)?.signal_date ?? run.period.start;
    return TEXT.ruleBuyV2(fmt(judged), pct);
  }
  const allIn = pct * run.strategy.max_positions >= 100;
  return allIn ? TEXT.ruleBuyAll(fmt(run.period.start), pct) : TEXT.ruleBuy(fmt(run.period.start), pct);
}

/** 들어오자마자 한 번 돌리는 주소. 지금 규칙으로 돌린 결과가 있으면 돌리지 않는다 (S8 흐름 다듬기) */
export const RUN_NOW_PATH = "/simulation?start=1";
