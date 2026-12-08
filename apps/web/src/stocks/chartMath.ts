/** 차트 덧그림 계산 (S10a·S10c). 순수 함수만 — chartMath.test.mjs로 확인한다. */
import type { Candle } from "../api";
import { roundHalfUp } from "./indicators.ts"; // .ts: node --test가 바로 읽게

/** 그 봉의 전날 대비: 직전 봉 종가 대비 차이와 %(소수 2자리). 일봉 = 직전 일봉, 주·월봉 = 직전 봉. 직전 봉이 없으면 null */
export function barChange(bars: Candle[], i: number, decimals: number): { change: number; pct: number } | null {
  if (i <= 0 || i >= bars.length) return null;
  const prev = bars[i - 1][4];
  const diff = bars[i][4] - prev;
  return { change: roundHalfUp(diff, decimals), pct: roundHalfUp((diff / prev) * 100, 2) };
}

/** 날짜(일봉 기준)가 든 봉 순번: 그 날짜 이하인 마지막 봉. 봉 날짜는 묶음의 첫 거래일이라 주·월봉도 같은 규칙. 없으면 null */
export function barIndexOf(bars: Candle[], day: string, from = 0): number | null {
  let found: number | null = null;
  for (let i = from; i < bars.length; i++) {
    if (bars[i][0] <= day) found = i;
    else break;
  }
  return found;
}

/** 범위 막대 점 위치 0~1: (값 − 저) / (고 − 저). 고 = 저면 가운데 */
export function dotRatio(value: number, low: number, high: number): number {
  if (high <= low) return 0.5;
  return Math.min(1, Math.max(0, (value - low) / (high - low)));
}

/** 정보 상자 가로 자리 (1280): 십자선 오른쪽 gap, 상자 끝이 가격 축 왼쪽 선을 넘으면 왼쪽 gap.
 * 반환 = 상자 왼쪽 끝 x */
export function boxLeft(x: number, boxW: number, plotW: number, gap: number): number {
  return x + gap + boxW > plotW ? x - gap - boxW : x + gap;
}
