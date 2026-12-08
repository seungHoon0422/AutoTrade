/** 툴바 → 범례 → 차트 (S9a.design 1절). 차트 그리기는 CandleChart(lazy, lightweight-charts). S7b 기간 표는 뺐다. */
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import type { ChartInterval, ChartRange, StockChart as Chart } from "../api";
import ErrorLine from "../components/ErrorLine";
import type { ChartLines } from "./CandleChart";
import ChartLegend from "./ChartLegend";
import ChartToolbar from "./ChartToolbar";
import type { Money } from "./money";
import { bollinger, MA_PERIODS, macd, rsi, sma } from "./indicators";
import { rangeLabel, TEXT, type ChartType } from "./stockText";
import type { Toggles } from "./toggles";

const CandleChart = lazy(() => import("./CandleChart"));

interface StockChartProps {
  money: Money;
  decimals: number;
  /** 지금 그리고 있는 값. 옵션을 바꾸는 중엔 앞 값 그대로 */
  chart: Chart;
  /** 고른 값(주소). 버튼은 바로 바뀐다 */
  range: ChartRange;
  interval: ChartInterval;
  type: ChartType;
  show: Toggles;
  onRange: (r: ChartRange) => void;
  onInterval: (i: ChartInterval) => void;
  onType: (t: ChartType) => void;
  onToggle: (key: keyof Toggles) => void;
  /** 옵션 바꾸다 실패: 범례·차트 대신 오류 한 줄 */
  error: "server" | "prices" | null;
  onRetry: () => void;
  retrying: boolean;
}

export default function StockChart(p: StockChartProps) {
  const { chart } = p;
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => setHover(null), [chart]);

  const hasVolume = useMemo(() => chart.bars.some((b) => b[5] !== null), [chart]);
  const lines: ChartLines = useMemo(() => {
    const closes = chart.bars.map((b) => b[4]);
    const css = getComputedStyle(document.documentElement); // 캔버스는 CSS 변수를 못 써서 토큰 값을 읽어 넘긴다
    return {
      ma: MA_PERIODS.map((n) => ({
        key: `ma${n}` as const,
        color: css.getPropertyValue(`--ind-ma${n}`).trim(),
        values: sma(closes, n),
      })),
      bb: bollinger(closes),
      rsi: rsi(closes),
      macd: macd(closes),
    };
  }, [chart]);

  const tone = chart.change > 0 ? "up" : chart.change < 0 ? "down" : "flat";
  return (
    <section className="stock-chart">
      <ChartToolbar
        range={p.range}
        interval={p.interval}
        type={p.type}
        show={p.show}
        hasVolume={hasVolume}
        onRange={p.onRange}
        onInterval={p.onInterval}
        onType={p.onType}
        onToggle={p.onToggle}
      />
      {p.error ? (
        <ErrorLine
          className="stock-chart-error"
          message={p.error === "prices" ? TEXT.pricesError : TEXT.serverError}
          retryLabel={TEXT.retry}
          onRetry={p.onRetry}
          retrying={p.retrying}
        />
      ) : (
        <>
          <ChartLegend
            money={p.money}
            decimals={p.decimals}
            chart={chart}
            range={chart.range}
            interval={chart.interval}
            show={p.show}
            hasVolume={hasVolume}
            lines={lines}
            hover={hover}
          />
          <div className="stock-chart-box">
            <Suspense fallback={<div className="stock-candle stock-candle-wait" />}>
              <CandleChart
                bars={chart.bars}
                from={chart.from}
                decimals={p.decimals}
                type={p.type}
                tone={tone}
                baseline={chart.first.close}
                show={p.show}
                hasVolume={hasVolume}
                lines={lines}
                onHover={setHover}
                label={TEXT.chartLabel(rangeLabel(chart.range))}
              />
            </Suspense>
          </div>
        </>
      )}
    </section>
  );
}
