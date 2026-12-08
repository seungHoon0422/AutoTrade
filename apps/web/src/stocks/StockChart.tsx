/** 툴바 → 차트 위 한 줄 → 차트 (S9a.design 1절, S10a.design). 차트 그리기는 CandleChart(lazy, lightweight-charts).
 * 정보 상자(HoverBox)와 기간 최고·최저(RangeMarks)는 차트 위에 덧씌운 HTML. */
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import type { ChartInterval, ChartRange, StockChart as Chart } from "../api";
import ErrorLine from "../components/ErrorLine";
import { formatNum } from "../format";
import type { ChartHover, ChartLayout, ChartLines, ChartMarks } from "./CandleChart";
import ChartLegend from "./ChartLegend";
import { barIndexOf } from "./chartMath";
import ChartToolbar from "./ChartToolbar";
import HoverBox from "./HoverBox";
import type { Money } from "./money";
import { bollinger, MA_PERIODS, macd, rsi, sma } from "./indicators";
import RangeMarks from "./RangeMarks";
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
  /** 1280 이상 넓은 배치(S10c): 화면 읽기 문장만 바뀐다 */
  wide?: boolean;
  /** 오늘 진행 중인 봉의 날짜(상자 첫 줄 "장 중"). 없으면 null */
  liveDay?: string | null;
}

/** 1일(분봉)에서 안 그리는 지표: 켜 둔 상태는 그대로, 그리기만 쉼(S11d) */
export const MINUTE_OFF: (keyof Toggles)[] = ["bb", "rsi", "macd"];

export default function StockChart(p: StockChartProps) {
  const { chart } = p;
  const minute = p.range === "1d";
  // 그리는 지표 = 켠 것 − 1일에서 쉬는 것
  const drawn: Toggles = useMemo(
    () => (minute ? { ...p.show, ...Object.fromEntries(MINUTE_OFF.map((k) => [k, false])) } : p.show),
    [minute, p.show],
  );
  const [hover, setHover] = useState<ChartHover | null>(null);
  const [layout, setLayout] = useState<ChartLayout | null>(null);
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

  // 기간 최고·최저 (D81, 일봉 기준 날짜) → 그 날짜가 든 봉
  const marks: ChartMarks | null = useMemo(() => {
    if (!chart.high || !chart.low) return null; // 1일 차트가 비었을 때(안 줘요, 연결 필요)
    const hi = barIndexOf(chart.bars, chart.high.date, chart.from);
    const lo = barIndexOf(chart.bars, chart.low.date, chart.from);
    if (hi === null || lo === null) return null;
    return { highIndex: hi, highPrice: chart.high.price, lowIndex: lo, lowPrice: chart.low.price };
  }, [chart]);

  const tone = !chart.change ? "flat" : chart.change > 0 ? "up" : chart.change < 0 ? "down" : "flat";
  const label = chart.high && chart.low
    ? `${TEXT.chartLabel(rangeLabel(chart.range), p.wide)} ${TEXT.chartExtremes(
        formatNum(chart.high.price, p.decimals),
        formatNum(chart.low.price, p.decimals),
      )}`
    : "";
  return (
    <section className="stock-chart">
      <ChartToolbar
        range={p.range}
        interval={p.interval}
        type={p.type}
        show={p.show}
        drawn={drawn}
        minute={minute}
        hasVolume={hasVolume}
        onRange={p.onRange}
        onInterval={p.onInterval}
        onType={p.onType}
        onToggle={p.onToggle}
      />
      {chart.state && chart.state !== "ok" ? (
        <div className="stock-chart-empty">
          {chart.state === "unavailable" ? (
            <ErrorLine message={TEXT.pricesError} retryLabel={TEXT.retry} onRetry={p.onRetry} retrying={p.retrying} />
          ) : (
            <p className="stock-muted">{chart.state === "not_connected" ? TEXT.minuteNotConnected : TEXT.unsupported}</p>
          )}
        </div>
      ) : p.error ? (
        <ErrorLine
          className="stock-chart-error"
          message={p.error === "prices" ? TEXT.pricesError : TEXT.serverError}
          retryLabel={TEXT.retry}
          onRetry={p.onRetry}
          retrying={p.retrying}
        />
      ) : (
        <>
          <ChartLegend money={p.money} decimals={p.decimals} chart={chart} show={drawn} lines={lines} />
          <div className="stock-chart-box">
            <Suspense fallback={<div className="stock-candle stock-candle-wait" />}>
              <CandleChart
                bars={chart.bars}
                from={chart.from}
                decimals={p.decimals}
                type={p.type}
                tone={tone}
                baseline={chart.first.close}
                show={drawn}
                hasVolume={hasVolume}
                lines={lines}
                marks={marks}
                onHover={setHover}
                onLayout={setLayout}
                label={label}
              />
            </Suspense>
            {layout && <RangeMarks layout={layout} high={chart.high.price} low={chart.low.price} decimals={p.decimals} />}
            {layout && hover && (
              <HoverBox
                chart={chart}
                type={p.type}
                decimals={p.decimals}
                show={drawn}
                hasVolume={hasVolume}
                lines={lines}
                hover={hover}
                layout={layout}
                liveDay={p.liveDay ?? null}
              />
            )}
          </div>
        </>
      )}
    </section>
  );
}
