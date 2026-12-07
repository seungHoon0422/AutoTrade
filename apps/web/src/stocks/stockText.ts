/** 종목 화면 문구 (S7a.design 4절, S7b.design 4절). 종목을 평가하는 말, 사고팔기 권유는 없다(절대 규칙 6). */
import type { ChartRange, Exchange } from "../api";

export const EXCHANGE: Record<Exchange, string> = {
  KOSPI: "코스피",
  KOSDAQ: "코스닥",
  NASDAQ: "나스닥",
  NYSE: "뉴욕",
};

export const RANGES: { value: ChartRange; label: string }[] = [
  { value: "1m", label: "1개월" },
  { value: "3m", label: "3개월" },
  { value: "1y", label: "1년" },
  { value: "5y", label: "5년" },
];

export const DEFAULT_RANGE: ChartRange = "1y";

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
  /** 기간 */
  rangeGroup: "기간",
  srRange: (range: string, price: string, pct: string, dir: "up" | "down" | "flat") =>
    dir === "flat" ? `${range} 동안 그대로예요` : `${range} 동안 ${price}, ${pct} ${dir === "up" ? "올랐어요" : "내렸어요"}`,
  chartLabel: (range: string) =>
    `${range} 종가 그래프예요. 아래 표에 처음, 마지막, 최고, 최저 종가가 있어요.`,
  tableCaption: (range: string) => `${range} 종가`,
  rows: { first: "처음", last: "마지막", high: "최고", low: "최저" },
  /** 관계 줄 (주어는 내 에이전트) */
  relCandidate: (year: number) => `내 에이전트가 ${year}년 모의매매에서 고를 수 있는 종목이에요.`,
  relStopped: (year: number, buy: string, stop: string) =>
    `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀고 ${stop}에 손절했어요.`,
  relHeld: (year: number, buy: string) => `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀고 끝까지 들고 있었어요.`,
  relBought: (year: number, buy: string) => `내 에이전트가 ${year}년 모의매매에서 ${buy}에 샀어요.`,
  relLink: (date: string) => `${date} 기록 보기`,
};
