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

  /** 엔진 v1 실행: 그날 종가 체결 */
  buyFirstDay: (pct: number) => `기간 첫날 종가로 맡긴 돈의 ${pct}%만큼 샀어요.`,
  buy: (pct: number) => `맡긴 돈의 ${pct}%만큼 샀어요.`,
  stop: (pct: number) => `산 값보다 ${pct}% 이상 내려서 그날 종가로 팔았어요.`,
  end: "팔지 않고 마지막 날 종가로 값만 매겼어요.",
  /** 엔진 v2 실행(D137·D138): 종가로 판단, 다음 시가로 체결, 정수 주라 예산 안에서 */
  buyV2: (pct: number) => `맡긴 돈의 ${pct}% 안에서 그날 시가로 샀어요.`,
  stopV2: (pct: number) => `산 값보다 ${pct}% 이상 내려서 다음 시가로 팔았어요.`,

  close: "그날 종가",
  /** v2 손절: 값 = 판단한 날 종가 (reason.signal_close) */
  signalClose: "판단한 날 종가",
  entry: "산 값",
  threshold: "손절 가격",
  pnl: "손익",

  srUp: (won: string) => `${won} 늘었어요`,
  srDown: (won: string) => `${won} 줄었어요`,
  srFlat: "그대로예요",

  noteUs: "수수료와 환율은 빼고 계산했어요.",
  noteKr: "수수료는 빼고 계산했어요.",
  noteV2Us: "마지막 날 다 팔아 원화로 바꿨다면 거래 비용을 내고 남는 돈이에요.",
  noteV2Kr: "마지막 날 다 팔았다면 거래 비용을 내고 남는 돈이에요.",
} as const;

interface RunLike {
  market: string;
  engine_version?: number;
}

const isV2 = (run: RunLike) => (run.engine_version ?? 1) >= 2;

/** 목록 아래 안내 한 줄. 엔진 버전이 문구를 고르는 유일한 기준 (D144) */
export function noteOf(run: RunLike): string {
  if (isV2(run)) return run.market === "us" ? TEXT.noteV2Us : TEXT.noteV2Kr;
  return run.market === "us" ? TEXT.noteUs : TEXT.noteKr;
}

/** 펼친 건의 문장 하나. 없으면 null */
export function sentenceOf(
  run: RunLike,
  trade: { action: string; reason: { entry?: string; position_size_pct?: number; stop_loss_pct?: number } },
): string | null {
  const r = trade.reason;
  const v2 = isV2(run);
  if (trade.action === "buy" && r.position_size_pct !== undefined) {
    if (v2) return TEXT.buyV2(r.position_size_pct);
    return r.entry === "first_day_equal" ? TEXT.buyFirstDay(r.position_size_pct) : TEXT.buy(r.position_size_pct);
  }
  if (trade.action === "stop" && r.stop_loss_pct !== undefined) {
    return v2 ? TEXT.stopV2(r.stop_loss_pct) : TEXT.stop(r.stop_loss_pct);
  }
  if (trade.action === "end") return TEXT.end;
  return null;
}

/** 손절 건 "종가" 칸 이름: v2는 판단한 날 종가, v1은 그날 종가 */
export function closeLabelOf(run: RunLike, action: string): string {
  return isV2(run) && action === "stop" ? TEXT.signalClose : TEXT.close;
}
