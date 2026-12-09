/** 미리보기 3개월 일봉 (S10b·S12d, 1280 이상만). 입문 = 선, 중급·숙련 = 캔들. 지표·거래량·십자선·상자 없음.
 * 높이 = 미리보기 남는 높이(--preview-chart-min~max). 차트 값은 표에 있어 화면 읽기에서 숨김. */
import { lazy, Suspense, useMemo } from "react";
import type { Candle } from "../api";
import type { ChartLines } from "./CandleChart";
import type { ChartType } from "./stockText";
import { defaultToggles } from "./toggles";

const CandleChart = lazy(() => import("./CandleChart"));

const NO_LINES: ChartLines = { ma: [], bb: { upper: [], mid: [], lower: [] }, rsi: [], macd: { macd: [], signal: [], hist: [] } };
const NO_SHOW = { ...defaultToggles("beginner"), volume: false };
const noop = () => {};

interface PreviewChartProps {
  decimals: number;
  type: ChartType;
  /** 3개월 일봉(끝 = 오늘 봉). null이면 차트 자리만 빔 */
  bars: Candle[] | null;
}

export default function PreviewChart({ decimals, type, bars }: PreviewChartProps) {
  const tone = useMemo(() => {
    if (!bars || bars.length < 2) return "flat" as const;
    const d = bars[bars.length - 1][4] - bars[0][4];
    return d > 0 ? ("up" as const) : d < 0 ? ("down" as const) : ("flat" as const);
  }, [bars]);
  return (
    <div className="preview-chart">
      {bars && bars.length > 0 && (
        <Suspense fallback={null}>
          <CandleChart
            bars={bars}
            from={0}
            decimals={decimals}
            type={type}
            tone={tone}
            baseline={bars[0][4]}
            show={NO_SHOW}
            hasVolume={false}
            lines={NO_LINES}
            marks={null}
            onHover={noop}
            onLayout={noop}
            label=""
            compact
          />
        </Suspense>
      )}
    </div>
  );
}
