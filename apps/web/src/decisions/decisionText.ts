/** 판단 기록 화면 문구 전부 (docs/steps/S4.design.md 6절, L1e2: L1e.design 4·5·8·9절). 공통 문구는 다른 화면과 같은 글자로 다시 적는다. */
import { formatWon } from "../format.ts"; // .ts: node --test가 바로 읽게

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
    skip: "못 샀어요",
  } as Record<string, string>,
  /** v2 end + reason.pending: 마지막 날 손절 판단만 하고 기간이 끝남 */
  pendingAction: "못 팔았어요",
  /** 못 산 줄의 금액 자리 (v2 skip reason.why) */
  skipWhy: { budget: "예산이 모자랐어요", no_open: "시가가 없었어요" } as Record<string, string>,

  /** 엔진 v1 실행: 그날 종가 체결 */
  buyFirstDay: (pct: number) => `기간 첫날 종가로 맡긴 돈의 ${pct}%만큼 샀어요.`,
  buy: (pct: number) => `맡긴 돈의 ${pct}%만큼 샀어요.`,
  stop: (pct: number) => `산 값보다 ${pct}% 이상 내려서 그날 종가로 팔았어요.`,
  end: "팔지 않고 마지막 날 종가로 값만 매겼어요.",
  /** 엔진 v2 실행(L1e2): 판단한 날이 문장에, "이날" = 목록 줄 날짜(체결일) */
  buyV2: (day: string, pct: number) => `${day} 종가를 보고 이날 시가에 맡긴 돈의 ${pct}% 안에서 샀어요.`,
  stopV2: (day: string, pct: number) => `${day} 종가가 산 값보다 ${pct}% 이상 내려서 이날 시가에 팔았어요.`,
  endV2: "마지막 날 종가에 판다고 보고 비용을 뺀 값이에요.",
  pendingV2: (day: string) => `${day} 종가로 손절 조건이 됐지만 기간이 끝나 팔지 못했어요.`,
  skipBudget: "예산으로는 1주도 살 수 없었어요.",
  skipBudgetCosts: "1주 값에 비용까지 더하면 예산을 넘었어요.",
  skipNoOpen: (day: string) => `${day}까지 시가가 없어서 사지 못했어요.`,

  close: "그날 종가",
  /** v2: 판단한 날 종가. 날짜가 라벨에 들어간다 */
  closeOn: (day: string) => `${day} 종가`,
  sold: "판 값",
  entry: "산 값",
  threshold: "손절 가격",
  shares: "주 수",
  sharesValue: (n: string) => `${n}주`,
  fxRate: "환율",
  fxRateValue: (rate: string) => `${rate} 원`,
  cost: "비용",
  budget: "예산",
  openOn: (day: string) => `${day} 시가`,
  oneShare: "1주 값",
  pnl: "손익",
  /** 숙련 목록 줄 끝 비용 칸 (열 제목이 없어 칸 안에 "비용") */
  costCell: (won: string) => `비용 ${won}`,

  srUp: (won: string) => `${won} 늘었어요`,
  srDown: (won: string) => `${won} 줄었어요`,
  srFlat: "그대로예요",

  noteUs: "수수료와 환율은 빼고 계산했어요.",
  noteKr: "수수료는 빼고 계산했어요.",
  /** v2인데 비용 합계가 없을 때만 (있으면 안 되는 경우) */
  noteV2Us: "마지막 날 다 팔아 원화로 바꿨다면 거래 비용을 내고 남는 돈이에요.",
  noteV2Kr: "마지막 날 다 팔았다면 거래 비용을 내고 남는 돈이에요.",
  /** v2 목록 아래 (입문·숙련 같음) */
  noteV2Total: (won: string) => `거래 비용은 모두 ${won}이에요.`,
} as const;

interface RunLike {
  market: string;
  engine_version?: number;
  summary?: { costs_krw?: Record<string, number> };
}

interface TradeLike {
  action: string;
  date?: string;
  price?: number | null;
  fx_rate?: number | null;
  signal_date?: string | null;
  reason: {
    entry?: string;
    position_size_pct?: number;
    stop_loss_pct?: number;
    budget_krw?: number;
    why?: string;
    pending?: { signal_date: string };
  };
}

const isV2 = (run: { engine_version?: number }) => (run.engine_version ?? 1) >= 2;

/** 목록 아래 안내 한 줄. 엔진 버전이 문구를 고르는 유일한 기준 (D144). v2는 비용 합계 */
export function noteOf(run: RunLike): string {
  if (isV2(run)) {
    const costs = run.summary?.costs_krw;
    if (costs) return TEXT.noteV2Total(formatWon(costs.total));
    return run.market === "us" ? TEXT.noteV2Us : TEXT.noteV2Kr;
  }
  return run.market === "us" ? TEXT.noteUs : TEXT.noteKr;
}

/** 목록 줄의 한 일. v2 end에 손절 대기가 남았으면 "못 팔았어요". 모르는 값은 빈 글자 */
export function actionOf(trade: TradeLike): string {
  if (trade.action === "end" && trade.reason.pending) return TEXT.pendingAction;
  return TEXT.action[trade.action] ?? "";
}

/** 못 산 건의 1주 값(원): 미국은 그날 시가 × 그날 환율 반올림, 국내는 시가. 시가가 없으면 undefined */
export function oneShareKrw(trade: TradeLike): number | undefined {
  if (trade.price === null || trade.price === undefined) return undefined;
  return Math.round(trade.price * (trade.fx_rate ?? 1));
}

/** 펼친 건의 문장 하나. 없으면 null. fmt = 날짜 글자 만들기 (연도 없이) */
export function sentenceOf(run: RunLike, trade: TradeLike, fmt: (day: string) => string = (d) => d): string | null {
  const r = trade.reason;
  const v2 = isV2(run);
  if (trade.action === "buy" && r.position_size_pct !== undefined) {
    if (v2 && trade.signal_date) return TEXT.buyV2(fmt(trade.signal_date), r.position_size_pct);
    return r.entry === "first_day_equal" ? TEXT.buyFirstDay(r.position_size_pct) : TEXT.buy(r.position_size_pct);
  }
  if (trade.action === "stop" && r.stop_loss_pct !== undefined) {
    if (v2 && trade.signal_date) return TEXT.stopV2(fmt(trade.signal_date), r.stop_loss_pct);
    return TEXT.stop(r.stop_loss_pct);
  }
  if (trade.action === "end") {
    if (!v2) return TEXT.end;
    return r.pending ? TEXT.pendingV2(fmt(r.pending.signal_date)) : TEXT.endV2;
  }
  if (trade.action === "skip") {
    if (r.why === "no_open") return trade.date ? TEXT.skipNoOpen(fmt(trade.date)) : null;
    if (r.why === "budget") {
      const one = oneShareKrw(trade);
      // 1주 값은 예산 안인데 못 산 경우 = 비용이 넘게 만든 경우 (L1e.design 10절 6)
      return one !== undefined && r.budget_krw !== undefined && one <= r.budget_krw
        ? TEXT.skipBudgetCosts
        : TEXT.skipBudget;
    }
  }
  return null;
}

/** "종가" 칸 이름: v2는 판단일이 들어간 라벨(closeDate), 없으면 그날 종가 (v1 손절도 그날 종가) */
export function closeLabelOf(closeDate: string | undefined, fmt: (day: string) => string = (d) => d): string {
  return closeDate ? TEXT.closeOn(fmt(closeDate)) : TEXT.close;
}
