import { useEffect, useMemo, useState } from "react";
import type { ChartRange, Market, StockChart as Chart } from "../api";
import ErrorLine from "../components/ErrorLine";
import LineChart, { type LineTone } from "../components/LineChart";
import { formatAbsPct, formatDate, formatPrice, formatSignedPct, formatSignedPrice } from "../format";
import { rangeLabel, RANGES, TEXT } from "./stockText";

interface StockChartProps {
  market: Market;
  /** 지금 그리고 있는 기간의 값. 기간을 바꾸는 중엔 앞 값 그대로 */
  chart: Chart;
  /** 고른 기간(주소). 버튼은 바로 바뀐다 */
  range: ChartRange;
  onRange: (range: ChartRange) => void;
  /** 기간 바꾸다 실패: 줄·차트·표 대신 오류 한 줄 */
  error: "server" | "prices" | null;
  onRetry: () => void;
  retrying: boolean;
}

/** 기간 버튼 → 처음보다(올려 보기 땐 그 날짜와 종가) → 선 차트 → 처음·마지막·최고·최저 표 */
export default function StockChart({ market, chart, range, onRange, error, onRetry, retrying }: StockChartProps) {
  const [hover, setHover] = useState<number | null>(null);
  const values = useMemo(() => chart.points.map((p) => p[1]), [chart]);
  useEffect(() => setHover(null), [chart]);

  const label = rangeLabel(chart.range);
  const tone: LineTone = chart.change > 0 ? "up" : chart.change < 0 ? "down" : "flat";
  const firstDay = formatDate(chart.first.date, true);

  let line;
  if (hover !== null && chart.points[hover]) {
    const [d, v] = chart.points[hover];
    line = (
      <span className="stock-change-visible" aria-hidden="true">
        <span className="sim-nowrap stock-muted">{formatDate(d, true)}</span>
        <span className="sim-nowrap stock-num">{formatPrice(v, market)}</span>
      </span>
    );
  } else if (chart.change === 0) {
    line = (
      <span className="stock-muted" aria-hidden="true">
        {TEXT.same(firstDay)}
      </span>
    );
  } else {
    line = (
      <span className="stock-change-visible" aria-hidden="true">
        <span className="sim-nowrap stock-muted">{TEXT.than(firstDay)}</span>
        <span className={`sim-nowrap stock-num ${tone === "up" ? "sim-up" : "sim-down"}`}>
          {formatSignedPrice(chart.change, market)} ({formatSignedPct(chart.change_pct)})
        </span>
      </span>
    );
  }

  const rows: [string, { date: string; close: number }][] = [
    [TEXT.rows.first, chart.first],
    [TEXT.rows.last, chart.last],
    [TEXT.rows.high, chart.high],
    [TEXT.rows.low, chart.low],
  ];

  return (
    <section className="stock-chart">
      <div className="stock-ranges" role="group" aria-label={TEXT.rangeGroup}>
        {RANGES.map((r) => (
          <button
            key={r.value}
            type="button"
            className={r.value === range ? "stock-range is-on" : "stock-range"}
            aria-pressed={r.value === range}
            onClick={() => onRange(r.value)}
          >
            {r.label}
          </button>
        ))}
      </div>
      {error ? (
        <ErrorLine
          className="stock-chart-error"
          message={error === "prices" ? TEXT.pricesError : TEXT.serverError}
          retryLabel={TEXT.retry}
          onRetry={onRetry}
          retrying={retrying}
        />
      ) : (
        <>
          <p className="stock-change stock-range-line">
            {line}
            <span className="sim-sr">
              {TEXT.srRange(
                label,
                formatPrice(Math.abs(chart.change), market),
                formatAbsPct(chart.change_pct),
                tone,
              )}
            </span>
          </p>
          <div className="stock-chart-box">
            <LineChart
              values={values}
              tone={tone}
              baseline={chart.first.close}
              label={TEXT.chartLabel(label)}
              onPoint={setHover}
            />
          </div>
          <table className="stock-table">
            <caption className="sim-sr">{TEXT.tableCaption(label)}</caption>
            <tbody>
              {rows.map(([name, p]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td className="stock-table-date">{formatDate(p.date, true)}</td>
                  <td className="stock-table-value">{formatPrice(p.close, market)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
