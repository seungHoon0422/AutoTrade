/** 판단 기록 화면 문구 전부 (docs/steps/S4.design.md 6절). 공통 문구는 다른 화면과 같은 글자로 다시 적는다. */

export const TEXT = {
  pageTitle: "판단 기록",
  /** h1: 판단 기록은 모의매매 안 하위 탭 (S8). 탭 제목은 pageTitle 그대로 */
  heading: "모의매매",
  loading: "불러오고 있어요",
  error: "서버에 연결하지 못했어요.",
  retry: "다시 시도",
  empty: "에이전트가 아직 없어요.",
  startOnboarding: "진단 시작",
  noRun: "아직 모의매매를 하지 않았어요.",
  goSimulation: "돌려 보기",
  notFound: "이 기록을 찾을 수 없어요.",
  noTrades: "이 모의매매에는 매매가 없어요.",

  /** 시각 줄: <time>{시각}</time> + 이 글자 */
  ranSuffix: (year: number) => `에 돌린 ${year}년 모의매매예요`,

  action: {
    buy: "샀어요",
    stop: "손절했어요",
    end: "들고 있었어요",
  } as Record<string, string>,

  buyFirstDay: (pct: number) => `기간 첫날 종가로 맡긴 돈의 ${pct}%만큼 샀어요.`,
  buy: (pct: number) => `맡긴 돈의 ${pct}%만큼 샀어요.`,
  stop: (pct: number) => `산 값보다 ${pct}% 이상 내려서 그날 종가로 팔았어요.`,
  end: "팔지 않고 마지막 날 종가로 값만 매겼어요.",

  close: "그날 종가",
  entry: "산 값",
  threshold: "손절 가격",
  pnl: "손익",

  srUp: (won: string) => `${won} 늘었어요`,
  srDown: (won: string) => `${won} 줄었어요`,
  srFlat: "그대로예요",

  noteUs: "수수료와 환율은 빼고 계산했어요.",
  noteKr: "수수료는 빼고 계산했어요.",
} as const;
