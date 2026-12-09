/** 매매 한 건 → 펼칠 값. 짝 찾기와 손익 계산은 여기 한 곳에만 (S4.spec "펼침 값", L1e2 v2 값).
 *  엔진이 종목마다 buy를 첫날 1건만 남기므로 같은 실행 안의 같은 종목 buy가 곧 짝이다.
 *  같은 종목을 여러 번 사게 되면(L단계) end.reason에 산 값을 저장하고 이 파일만 고친다. */
import type { Trade } from "../api";

/** 같은 실행, 같은 종목의 buy. 없으면 undefined */
export function buyOf(trades: readonly Trade[], code: string): Trade | undefined {
  return trades.find((t) => t.action === "buy" && t.code === code);
}

/** 화면 순서 = 필드 순서 (L1e.design 5절). v1은 close·entry·threshold·pnlKrw만 */
export interface Detail {
  /** 종가 (시장 통화). v1 손절 = 그날 종가(price), v2 손절·못 팔았어요 = 판단한 날 종가, end = 마지막 종가.
   *  buy는 산 값과 같아서 따로 두지 않는다 */
  close?: number;
  /** v2: 종가를 본 판단일. 있으면 라벨에 날짜("1월 6일 종가"), 없으면 "그날 종가" */
  closeDate?: string;
  /** v2 손절: 판 값 = 체결가(다음 날 시가) */
  sold?: number;
  /** 산 값 (시장 통화) */
  entry?: number;
  /** 손절 가격 (시장 통화) */
  threshold?: number;
  /** v2 못 산 건: 종목 예산 (원) */
  budget?: number;
  /** v2 예산 때문에 못 산 건: 그날 시가 (시장 통화)와 그 날짜 */
  open?: number;
  openDate?: string;
  /** v2: 정수 주 */
  shares?: number;
  /** v2 미국: 쓴 환율 */
  fxRate?: number;
  /** v2 미국 예산 때문에 못 산 건: 1주 값 (원, 시가 × 환율 반올림). 국내는 시가와 같아 따로 두지 않는다 */
  oneShareKrw?: number;
  /** v2: 이 건의 비용 항목 (원) + total */
  costs?: Record<string, number>;
  /** 손익 (원) = 이 건 amount_krw − 짝 buy amount_krw (비용 반영) */
  pnlKrw?: number;
}

/** 표에 보일 값. 짝 buy를 못 찾으면 산 값과 손익은 빠진다. v2 = 엔진 v2 실행 (Run.engine_version ≥ 2) */
export function detailOf(trades: readonly Trade[], trade: Trade, v2 = false): Detail {
  const price = trade.price ?? undefined; // v2 skip(no_open)만 null
  if (v2 && trade.action === "skip") {
    const budget = trade.reason.budget_krw;
    if (trade.reason.why !== "budget" || price === undefined) return { budget };
    const fxRate = trade.fx_rate ?? undefined;
    return {
      budget,
      open: price,
      openDate: trade.date,
      fxRate,
      oneShareKrw: fxRate === undefined ? undefined : Math.round(price * fxRate),
    };
  }
  const extra: Detail = v2
    ? { shares: trade.shares, fxRate: trade.fx_rate ?? undefined, costs: trade.costs_krw }
    : {};
  if (trade.action === "buy") return { entry: price, ...extra };
  const buy = buyOf(trades, trade.code);
  const pnlKrw = buy ? trade.amount_krw - buy.amount_krw : undefined;
  if (trade.action === "stop") {
    if (!v2) {
      return {
        close: trade.reason.signal_close ?? price,
        entry: trade.reason.entry_price ?? buy?.price ?? undefined,
        threshold: trade.reason.threshold,
        pnlKrw,
      };
    }
    return {
      close: trade.reason.signal_close ?? price,
      closeDate: trade.signal_date ?? undefined,
      sold: price,
      entry: trade.reason.entry_price ?? buy?.price ?? undefined,
      threshold: trade.reason.threshold,
      ...extra,
      pnlKrw,
    };
  }
  if (trade.action === "end") {
    const pending = v2 ? trade.reason.pending : undefined;
    return {
      close: pending ? pending.signal_close : price,
      ...(pending ? { closeDate: pending.signal_date } : {}),
      entry: buy?.price ?? undefined,
      ...extra,
      pnlKrw,
    };
  }
  return {};
}

/** 주소의 숫자 값: 0 이상 정수 글자만, 아니면 null */
export function parseIndex(value: string | null): number | null {
  return value !== null && /^\d+$/.test(value) ? Number(value) : null;
}
