/** 종목 화면 문구 (S7a.design 4절, S7b.design 4절, S9a.design 6절).
 * 종목을 평가하는 말, 사고팔기 권유, 지표 해석 말은 없다(절대 규칙 6, D89). */
import type { ChartInterval, ChartRange, Exchange } from "../api";

export const EXCHANGE: Record<Exchange, string> = {
  KOSPI: "코스피",
  KOSDAQ: "코스닥",
  NASDAQ: "나스닥",
  NYSE: "뉴욕",
};

export const RANGES: { value: ChartRange; label: string }[] = [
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
  d: ["1m", "3m", "6m", "1y", "3y", "5y"],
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

/** 1년 넘는 기간이면 375 범례 날짜에 연도를 붙인다 */
export function longRange(range: ChartRange): boolean {
  return range === "3y" || range === "5y";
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
  /** 지표 줄 */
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
  chartLabel: (range: string) => `${range} 차트예요. 숫자는 아래 시세 표와 일별 시세에 있어요.`,
  /** 시세 표 */
  quoteCaption: (date: string) => `${date} 시세`,
  w52High: "52주 최고",
  w52Low: "52주 최저",
  marketCap: "시가총액",
  shares: "상장주식수",
  sharesUnit: (n: string) => `${n} 주`,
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
  /** 관계 줄 (주어는 내 에이전트) */
  relCandidate: (year: number) => `내 에이전트가 ${year}년 모의매매에서 고를 수 있는 종목이에요.`,
  relStopped: (year: number, buy: string, stop: string) =>
    `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀고 ${stop}에 손절했어요.`,
  relHeld: (year: number, buy: string) => `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀고 끝까지 들고 있었어요.`,
  relBought: (year: number, buy: string) => `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀어요.`,
  relLink: (date: string) => `${date} 기록 보기`,
};
