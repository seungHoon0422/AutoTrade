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
  noteUs: "수수료와 환율은 빼고 계산했어요.",
  noteKr: "수수료는 빼고 계산했어요.",

  detailsShow: "종목과 규칙 보기",
  detailsHide: "종목과 규칙 접기",
  symbolsLine: (date: string, n: number) => `${date}에 시가총액이 가장 컸던 ${n}종목이에요.`,
  stoppedOn: (date: string) => `${date}에 손절했어요`,
  heldUntil: (date: string) => `${date}까지 들고 있었어요`,
  ruleBuy: (date: string, pct: number) => `${date}에 종목마다 맡긴 돈의 ${pct}%씩 사고, 나머지는 현금으로 뒀어요.`,
  ruleBuyAll: (date: string, pct: number) => `${date}에 종목마다 맡긴 돈의 ${pct}%씩 샀어요.`,
  ruleStop: (pct: number) => `산 값보다 ${pct}% 내리면 팔고, 다시 사지 않았어요.`,
  locked: "기간과 맡긴 돈은 에이전트가 바꿀 수 없어요.",
} as const;

/** 들어오자마자 한 번 돌리는 주소. 지금 규칙으로 돌린 결과가 있으면 돌리지 않는다 (S8 흐름 다듬기) */
export const RUN_NOW_PATH = "/simulation?start=1";
