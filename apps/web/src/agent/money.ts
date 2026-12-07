/** "{B}원을 맡기면" 계산 (docs/steps/S2.design.md 1절). 순수 함수 — 화면 state·API 없음. */
import type { KeyValueKey } from "../api";

/** 기본 기준 금액(만 원). 1,000만 원 */
export const DEFAULT_AMOUNT_MAN = 1000;
/** 입력 유효 범위(만 원): 100만 원 ~ 10억 원 */
export const AMOUNT_MIN_MAN = 100;
export const AMOUNT_MAX_MAN = 100_000;
export const WON_PER_MAN = 10_000;

export interface Money {
  /** 기준 금액(원) */
  base: number;
  /** 1회 매수 금액 */
  buy: number;
  /** 한 종목 손절 시 잃는 금액 */
  stop: number;
  /** N종목 모두 손절 시 잃는 금액 */
  all: number;
  /** 맡긴 돈 대비 % (설정값으로 계산) */
  lossPct: number;
  /** N종목을 다 채웠을 때 투자 금액 (기준 금액을 넘지 않음) */
  invest: number;
  cash: number;
  /** 막대 채움 0~1 */
  fill: number;
}

/** 각 단계는 앞 단계의 반올림된 값으로 계산해서 화면 숫자끼리 곱이 맞게 한다. */
export function computeMoney(base: number, kv: Record<KeyValueKey, number>): Money {
  const P = kv.position_size_pct;
  const N = kv.max_positions;
  const S = kv.stop_loss_pct;
  const buy = Math.round((base * P) / 100);
  const stop = Math.round((buy * S) / 100);
  const all = stop * N;
  const lossPct = (P * S * N) / 100;
  const invest = Math.min(buy * N, base);
  const cash = base - invest;
  return { base, buy, stop, all, lossPct, invest, cash, fill: base > 0 ? invest / base : 0 };
}

/** 입력 문자열(만 원, 숫자만)이 유효하면 만 원 정수, 아니면 null */
export function parseAmountMan(draft: string): number | null {
  if (!/^\d+$/.test(draft)) return null;
  const n = Number(draft);
  return n >= AMOUNT_MIN_MAN && n <= AMOUNT_MAX_MAN ? n : null;
}
