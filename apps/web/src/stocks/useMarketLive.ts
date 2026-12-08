/** 시장 칸 지금 값 (S11e): 코스피·코스닥은 국내 장 열림이면 30초(닫힘이면 다음 상태 바뀔 때), 원/달러는 60초.
 * 두 묶음을 따로 불러 닫힌 지수는 폴링 0. 첫 값은 /api/market 응답의 live, 그다음은 이 폴링 값. 미국 지수는 부르지 않음(지난 종가). */
import { useCallback } from "react";
import { getMarketLive, type Live, type MarketItem, type Panel } from "../api";
import { liveOf, nextDelay } from "./liveMath";
import { usePoll } from "./usePoll";

const INDEX_CODES = ["KS11", "KQ11"];
const FX_CODES = ["USDKRW"];
const INDEX_MS = 30_000;
const FX_MS = 60_000;

function soonest(panels: Record<string, Panel<Live>>, nowMs: number, every: number): number | null {
  const ds = Object.values(panels)
    .map((p) => nextDelay(p, nowMs, every))
    .filter((d): d is number => d !== null);
  return ds.length ? Math.min(...ds) : null;
}

export function useMarketLive(enabled: boolean): Record<string, Panel<Live>> {
  const idx = usePoll(
    enabled ? "index" : null,
    useCallback(() => getMarketLive(INDEX_CODES), []),
    (v, now) => soonest(v, now, INDEX_MS),
  );
  const fx = usePoll(
    enabled ? "fx" : null,
    useCallback(() => getMarketLive(FX_CODES), []),
    (v, now) => soonest(v, now, FX_MS),
  );
  return { ...(idx ?? {}), ...(fx ?? {}) };
}

/** 칸 하나에 보일 값: 지금 값이 있으면 그 값, 없으면 지난 종가(S10b 그대로) */
export interface CellValue {
  value: number;
  change: number | null;
  pct: number | null;
  /** 화면 읽기 날짜 */
  day: string;
  live: Live | null;
  stale: boolean;
  /** 미국 지수(안 줘요): 지난 종가 라벨 */
  lastClose: boolean;
}

export function cellValue(item: MarketItem, polled: Panel<Live> | undefined): CellValue | null {
  const panel = polled ?? item.live;
  const live = liveOf(panel);
  if (live) {
    return {
      value: live.price,
      change: live.change,
      pct: live.change_pct,
      day: live.bar?.date ?? item.last?.date ?? "",
      live,
      stale: !!panel && (panel.stale || panel.state === "unavailable"),
      lastClose: false,
    };
  }
  if (item.error || !item.last) return null;
  return {
    value: item.last.close,
    change: item.change ?? null,
    pct: item.change_pct ?? null,
    day: item.last.date,
    live: null,
    stale: false,
    lastClose: panel?.state === "unsupported",
  };
}
