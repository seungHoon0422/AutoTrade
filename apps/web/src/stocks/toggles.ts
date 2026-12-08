/** 차트에서 켜고 끄는 것 (S9a). 화면 상태라 주소에 안 남고, 새로고침하면 경험 기본값(스펙 입문/숙련 표). */
import type { Experience } from "../api";
import type { ChartType } from "./stockText";

export interface Toggles {
  ma5: boolean;
  ma20: boolean;
  ma60: boolean;
  ma120: boolean;
  bb: boolean;
  volume: boolean;
  rsi: boolean;
  macd: boolean;
}

/** 지표 색 막대 (메뉴, 칩, 정보 상자 공용). 차트 선 색과 같다(CandleChart). 거래량은 자기 칸이 있어 막대 없음 */
export const SWATCH: Record<keyof Toggles, string | null> = {
  ma5: "var(--ind-ma5)",
  ma20: "var(--ind-ma20)",
  ma60: "var(--ind-ma60)",
  ma120: "var(--ind-ma120)",
  bb: "var(--ink-500)",
  volume: null,
  rsi: "var(--ink-900)",
  macd: "var(--ink-900)",
};

/** 켠 지표 수 (지표 버튼 숫자). 거래량 없는 종목은 거래량을 세지 않는다 */
export function countOn(show: Toggles, hasVolume: boolean): number {
  return (Object.keys(show) as (keyof Toggles)[]).filter((k) => show[k] && (k !== "volume" || hasVolume)).length;
}

export function defaultToggles(experience: Experience): Toggles {
  const expert = experience === "expert";
  return {
    ma5: expert,
    ma20: expert,
    ma60: expert,
    ma120: expert,
    bb: false,
    volume: experience !== "beginner",
    rsi: false,
    macd: false,
  };
}

export function defaultType(experience: Experience): ChartType {
  return experience === "beginner" ? "line" : "candle";
}

/** 일별 시세는 숙련만 처음부터 펼침 */
export function defaultDailyOpen(experience: Experience): boolean {
  return experience === "expert";
}
