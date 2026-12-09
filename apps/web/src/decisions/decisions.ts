/** 매매 한 건 → 펼칠 값. 짝 찾기와 손익 계산은 여기 한 곳에만 (S4.spec "펼침 값").
 *  엔진이 종목마다 buy를 첫날 1건만 남기므로 같은 실행 안의 같은 종목 buy가 곧 짝이다.
 *  같은 종목을 여러 번 사게 되면(L단계) end.reason에 산 값을 저장하고 이 파일만 고친다. */
import type { Trade } from "../api";

/** 같은 실행, 같은 종목의 buy. 없으면 undefined */
export function buyOf(trades: readonly Trade[], code: string): Trade | undefined {
  return trades.find((t) => t.action === "buy" && t.code === code);
}

export interface Detail {
  /** 종가 (시장 통화). 손절은 판단한 날 종가(v2 reason.signal_close, v1은 그날 종가 = price).
   *  buy는 산 값과 같아서 따로 두지 않는다 */
  close?: number;
  /** 산 값 (시장 통화) */
  entry?: number;
  /** 손절 가격 (시장 통화) */
  threshold?: number;
  /** 손익 (원) = 이 건 amount_krw − 짝 buy amount_krw */
  pnlKrw?: number;
}

/** 표에 보일 값. 짝 buy를 못 찾으면 산 값과 손익은 빠진다 */
export function detailOf(trades: readonly Trade[], trade: Trade): Detail {
  if (trade.action === "buy") return { entry: trade.price };
  const buy = buyOf(trades, trade.code);
  const pnlKrw = buy ? trade.amount_krw - buy.amount_krw : undefined;
  if (trade.action === "stop") {
    return {
      close: trade.reason.signal_close ?? trade.price,
      entry: trade.reason.entry_price ?? buy?.price,
      threshold: trade.reason.threshold,
      pnlKrw,
    };
  }
  if (trade.action === "end") return { close: trade.price, entry: buy?.price, pnlKrw };
  return {};
}

/** 주소의 숫자 값: 0 이상 정수 글자만, 아니면 null */
export function parseIndex(value: string | null): number | null {
  return value !== null && /^\d+$/.test(value) ? Number(value) : null;
}
