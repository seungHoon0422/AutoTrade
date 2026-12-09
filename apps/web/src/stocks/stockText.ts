/** 종목 화면 문구 (S7a.design 4절, S7b.design 4절, S9a.design 6절).
 * 종목을 평가하는 말, 사고팔기 권유, 지표 해석 말은 없다(절대 규칙 6, D89). */
import type { BoardSort, ChartInterval, ChartRange, Exchange, StockKind } from "../api";

export const EXCHANGE: Record<Exchange, string> = {
  KOSPI: "코스피",
  KOSDAQ: "코스닥",
  NASDAQ: "나스닥",
  NYSE: "뉴욕",
  AMEX: "아멕스",
};

export const RANGES: { value: ChartRange; label: string }[] = [
  { value: "1d", label: "1일" },
  { value: "1m", label: "1개월" },
  { value: "3m", label: "3개월" },
  { value: "6m", label: "6개월" },
  { value: "1y", label: "1년" },
  { value: "3y", label: "3년" },
  { value: "5y", label: "5년" },
];

export const DEFAULT_RANGE: ChartRange = "1y";

export const INTERVALS: { value: ChartInterval; label: string }[] = [
  { value: "d", label: "일봉" },
  { value: "w", label: "주봉" },
  { value: "m", label: "월봉" },
];

export const DEFAULT_INTERVAL: ChartInterval = "d";

/** 봉 단위마다 고를 수 있는 기간 (서버 chart.ALLOWED와 같음, D82) */
const ALLOWED: Record<ChartInterval, ChartRange[]> = {
  d: ["1d", "1m", "3m", "6m", "1y", "3y", "5y"],
  w: ["3m", "6m", "1y", "3y", "5y"],
  m: ["1y", "3y", "5y"],
};

export function allowed(range: ChartRange, interval: ChartInterval): boolean {
  return ALLOWED[interval].includes(range);
}

export type ChartType = "candle" | "line";

export const TYPES: { value: ChartType; label: string }[] = [
  { value: "candle", label: "캔들" },
  { value: "line", label: "선" },
];

export function rangeLabel(range: ChartRange): string {
  return RANGES.find((r) => r.value === range)?.label ?? "";
}

export const TEXT = {
  menu: "종목",
  title: "종목",
  placeholder: "이름이나 코드",
  searchLabel: "종목 찾기",
  listLabel: "찾은 종목",
  found: (n: number) => `${n}개 찾았어요`,
  noResults: "찾는 종목이 없어요.",
  listingError: "종목 목록을 아직 받지 못했어요.",
  serverError: "서버에 연결하지 못했어요.",
  pricesError: "시세를 받지 못했어요.",
  retry: "다시 시도",
  loading: "시세를 받고 있어요",
  notFound: "이 종목을 찾을 수 없어요.",
  /** 머리 날짜 줄 */
  closeOn: (date: string) => `${date} 종가예요.`,
  /** 등락 줄 앞: "{M월 D일}보다" / 0이면 "{M월 D일}과 같아요" */
  than: (date: string) => `${date}보다`,
  same: (date: string) => `${date}과 같아요`,
  /** 화면 읽기: "12월 3일보다 500 원, 0.85% 올랐어요" */
  srChange: (date: string, price: string, pct: string, up: boolean) =>
    `${date}보다 ${price}, ${pct} ${up ? "올랐어요" : "내렸어요"}`,
  /** 툴바 (aria-label) */
  rangeGroup: "기간",
  intervalGroup: "봉",
  typeGroup: "차트 모양",
  indicatorGroup: "지표",
  indicatorButton: "지표",
  indicatorCount: (n: number) => (n > 0 ? `지표 ${n}` : "지표"),
  /** 지표 이름 (메뉴, 칩, 상자) */
  ma: "이동평균",
  maAria: (n: number) => `이동평균 ${n}`,
  bollinger: "볼린저밴드",
  volume: "거래량",
  rsi: "RSI",
  macd: "MACD",
  signal: "시그널",
  hist: "차이",
  /** 범례 1줄 올려 보기 */
  open: "시가",
  high: "고가",
  low: "저가",
  close: "종가",
  week: (date: string) => `${date} 주`,
  month: (y: number, m: number) => `${y}년 ${m}월`,
  srRange: (range: string, price: string, pct: string, dir: "up" | "down" | "flat") =>
    dir === "flat" ? `${range} 동안 그대로예요` : `${range} 동안 ${price}, ${pct} ${dir === "up" ? "올랐어요" : "내렸어요"}`,
  chartLabel: (range: string, wide = false) =>
    wide ? `${range} 차트예요. 숫자는 옆 일별 시세에 있어요.` : `${range} 차트예요. 숫자는 아래 시세 표와 일별 시세에 있어요.`,
  /** 차트 aria 끝 (S10a.design 6절) */
  chartExtremes: (high: string, low: string) => `이 기간 최고는 ${high}, 최저는 ${low}이에요.`,
  /** 정보 상자 (S10a.design 5절) */
  prevDiff: "전날 대비",
  bbUpper: "볼린저 위",
  bbMid: "볼린저 가운데",
  bbLower: "볼린저 아래",
  /** 기간 최고·최저 표시 */
  markHigh: "최고",
  markLow: "최저",
  /** 툴팁 (S10a.design 8절). 공식 사실만, 쓰는 법·해석 없음. 기간 버튼엔 없음 */
  tipInterval: { d: "하루가 막대 하나예요.", w: "한 주가 막대 하나예요.", m: "한 달이 막대 하나예요." } as Record<ChartInterval, string>,
  tipIntervalOff: { d: "", w: "주봉은 3개월부터 볼 수 있어요.", m: "월봉은 1년부터 볼 수 있어요." } as Record<ChartInterval, string>,
  tipType: { candle: "시가, 고가, 저가, 종가를 막대 하나로 그려요.", line: "종가만 이어서 그려요." } as Record<ChartType, string>,
  tipIndicator: "차트에 함께 볼 값을 골라요.",
  tipMa: (n: number) => `최근 막대 ${n}개 종가의 평균이에요.`,
  tipBollinger: "20개 평균에서 위아래로 표준편차 2배만큼 그어요.",
  tipVolume: "막대마다 거래된 주식 수예요.",
  tipRsi: "14개 막대 동안 오른 폭이 전체 움직임에서 차지하는 비율이에요.",
  tipMacd: "12개 평균과 26개 평균의 차이예요. 시그널은 그 9개 평균이에요.",
  /** 시세 표 */
  quoteCaption: (date: string) => `${date} 시세`,
  w52High: "52주 최고",
  w52Low: "52주 최저",
  marketCap: "시가총액",
  shares: "발행주식수",
  sharesUnit: (n: string) => `${n} 주`,
  /** 넓은 머리 (S10c.design 5절) */
  range1d: "1일 범위",
  range52w: "52주 범위",
  srRange1d: (low: string, high: string) => `오늘 ${low}에서 ${high} 사이였어요.`,
  srRange52w: (low: string, high: string) => `52주 동안 ${low}에서 ${high} 사이였어요.`,
  amount: "거래대금",
  dailyTitle: "일별 시세",
  /** 일별 시세 */
  dailyOpen: "일별 시세 보기",
  dailyClose: "일별 시세 접기",
  dailyCaption: "최근 20거래일 시세",
  dailyDate: "날짜",
  dailyChange: "전날 대비",
  /** 시장 (S9b.design 5절) */
  marketLabel: "시장",
  marketLoading: "불러오고 있어요",
  marketFailed: "받지 못했어요",
  indexNotFound: "이 지수를 찾을 수 없어요.",
  /** 칸 화면 읽기: "12월 4일 기준 5,223.94, 전날보다 0.34% 내렸어요" */
  srMarketItem: (date: string, value: string, pct: string, dir: "up" | "down" | "flat") =>
    `${date} 기준 ${value}, 전날보다 ${dir === "flat" ? "그대로예요" : `${pct} ${dir === "up" ? "올랐어요" : "내렸어요"}`}`,
  /** 지수 줄 툴팁 (S10b.design 5절) */
  tipCloseOn: (date: string) => `${date} 종가예요.`,
  /** 종목 표 (S10b.design 5절). 탭 이름은 측정값 이름만(D93) */
  sortGroup: "정렬",
  sorts: [
    { value: "amount", label: "거래대금", tip: "기준 시각까지 거래된 금액이에요." },
    { value: "volume", label: "거래량", tip: "기준 시각까지 거래된 주식 수예요." },
    { value: "gainers", label: "상승률", tip: "전날 종가보다 많이 오른 순서예요." },
    { value: "losers", label: "하락률", tip: "전날 종가보다 많이 내린 순서예요." },
    { value: "cap", label: "시가총액", tip: "주가에 발행주식수를 곱한 값이에요." },
  ] as { value: BoardSort; label: string; tip: string }[],
  colRank: "순위",
  colName: "종목",
  colPrice: "현재가",
  colPct: "등락률",
  colAmount: "거래대금",
  colVolume: "거래량",
  colCap: "시가총액",
  boardCaption: (sort: string, asOf: string) => (asOf ? `${sort} 순 국내 종목, ${asOf}` : `${sort} 순 국내 종목`),
  srPct: (pct: string, up: boolean) => `${pct} ${up ? "올랐어요" : "내렸어요"}`,
  boardError: "종목 시세를 받지 못했어요.",
  boardNotConnected: "종목 표는 토스증권을 연결하면 보여요.",
  previewLabel: "미리보기",
  /** 관계 줄 (주어는 내 에이전트) */
  relCandidate: (year: number) => `내 에이전트가 ${year}년 모의매매에서 고를 수 있는 종목이에요.`,
  relStopped: (year: number, buy: string, stop: string) =>
    `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀고 ${stop}에 손절했어요.`,
  relHeld: (year: number, buy: string) => `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀고 끝까지 들고 있었어요.`,
  relBought: (year: number, buy: string) => `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀어요.`,
  relLink: (date: string) => `${date} 기록 보기`,
  /* ---- S11 토스 연결 (S11.design 9절) ---- */
  asOf: (time: string) => `${time} 기준`,
  srAsOf: (label: string, time: string | null) => (time ? `${label}, ${time} 기준` : label),
  staleTip: (time: string) => `${time} 뒤로 새 값을 받지 못했어요.`,
  lastClose: "지난 종가",
  tipPhase: {
    pre: "정규장 전에 열리는 거래예요.",
    after: "정규장 뒤에 열리는 거래예요.",
    day: "한국 낮 시간에 열리는 거래예요.",
  } as Record<string, string>,
  unsupported: "이 정보는 지금 연결된 곳에서 안 줘요.",
  /** 종목 정보 (S11b) */
  kind: { etf: "ETF", etn: "ETN", reit: "리츠", dr: "예탁증서", fund: "인프라펀드" } as Partial<Record<StockKind, string>>,
  leverage: (n: number) => `${n < 0 ? "−" : ""}${Math.abs(n)}배`,
  notice: {
    LIQUIDATION_TRADING: "정리매매",
    OVERHEATED: "단기과열종목",
    INVESTMENT_WARNING: "투자경고",
    INVESTMENT_RISK: "투자위험",
    STOCK_WARRANTS: "신주인수권",
  } as Record<string, string>,
  noticeOther: "거래소 지정 사항",
  suspended: "거래정지",
  period: (start: string, end: string) => `${start}~${end}`,
  since: (start: string) => `${start}부터`,
  infoToggle: "종목 정보",
  upperLimit: "상한가",
  lowerLimit: "하한가",
  listedOn: "상장일",
  usd: (v: string) => `${v} 달러`,
  more: "더 보기",
  less: "접기",
  /** 1일 차트 (S11d) */
  inProgress: "장 중",
  tipIntervalMinute: "1일은 1분 막대로만 볼 수 있어요.",
  tipFromMonth: (name: string) => `${name}는 1개월부터 볼 수 있어요.`,
  minuteNotConnected: "1일 차트는 토스증권을 연결하면 보여요.",
  /** 종목 표 국내/미국 (S11f) */
  marketTabs: "시장",
  tabKr: "국내",
  tabUs: "미국",
  dollar: (label: string) => `${label}(달러)`,
  usNotConnected: "미국 종목 표는 토스증권을 연결하면 보여요.",
  tipCapOff: "미국 시가총액은 지금 계산할 수 없어요.",
  boardCaptionUs: (sort: string, asOf: string) => (asOf ? `${sort} 순 미국 종목, ${asOf}` : `${sort} 순 미국 종목`),
  /** 투자자별 매매 (S11g) */
  invTitle: "투자자별 매매",
  invIndividual: "개인",
  invForeign: "외국인",
  invInstitution: "기관",
  invRate: "외국인 보유율",
  invRateShort: "보유율",
  invDate: "날짜",
  provisional: "잠정",
  invNotConnected: "투자자별 매매는 토스증권을 연결하면 보여요.",
  invFailed: "투자자별 매매를 받지 못했어요.",
  invCaption: "최근 20거래일 투자자별 순매수, 단위 주",
  /* ---- S12 상세 오른쪽 패널 (S12.design 9절) ---- */
  panelTabs: "상세 정보",
  tabDaily: "일별 시세",
  tabBook: "호가",
  tabFlow: "동향",
  tabSector: "섹터",
  /** 호가 (S12e) */
  bookAsk: "매도 잔량",
  bookPrice: "가격",
  bookBid: "매수 잔량",
  bookTrades: "체결",
  bookTime: "시각",
  bookQty: "수량",
  bookNotConnected: "호가는 토스증권을 연결하면 보여요.",
  bookFailed: "호가를 받지 못했어요.",
  srBook: (time: string | null) => (time ? `호가, ${time} 기준` : "호가"),
  srNow: "현재가",
  tradesCaption: "최근 체결",
  /** 동향 (S12f) */
  flowChips: "동향 종류",
  chipInvestor: "투자자",
  chipProgram: "프로그램",
  chipShort: "공매도",
  chipCredit: "신용",
  chipLending: "대차",
  flowDate: "날짜",
  arbNet: "차익 순매수",
  nonNet: "비차익 순매수",
  arbBuy: "차익 매수",
  arbSell: "차익 매도",
  nonBuy: "비차익 매수",
  nonSell: "비차익 매도",
  shortVolume: "거래량",
  shortAmount: "거래대금",
  shortRate: "비중",
  marginBalance: "융자 잔고",
  loanBalance: "대주 잔고",
  balanceRate: "잔고율",
  supplyRate: "공여율",
  lendExecuted: "체결",
  lendRepaid: "상환",
  lendBalance: "잔고",
  lendAmount: "잔고 금액",
  flowNotConnected: "동향은 토스증권을 연결하면 보여요.",
  flowFailed: (chip: string) => `${chip} 기록을 받지 못했어요.`,
  flowCaption: (chip: string) => `최근 20거래일 ${chip}`,
  /** 섹터 (S12g) */
  sectorStock: "종목",
  sectorPrice: "현재가",
  sectorCap: "시가총액",
  sectorUnit: (label: string, currency: "KRW" | "USD" | null) =>
    currency === "KRW" ? `${label}(원)` : currency === "USD" ? `${label}(달러)` : label,
  sectorNotConnected: "섹터는 토스증권을 연결하면 보여요.",
  sectorFailed: "섹터를 받지 못했어요.",
  sectorPaths: "섹터",
  sectorCaption: (name: string) => `${name} 섹터 종목`,
};
