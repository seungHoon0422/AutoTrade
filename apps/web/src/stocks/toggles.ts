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
