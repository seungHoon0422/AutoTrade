/** 차트 위 한 줄 (S10a.design 4절): 1줄 S7b "처음보다" 문장, 2줄 켠 지표 칩(색 막대 + 이름 + 마지막 봉 값).
 * 올려 보기 때 이 줄은 안 바뀐다(값은 정보 상자 몫). 줄 수는 켠 지표로만 정해진다(S9a). 거래량은 칩 없음.
 * 값만, 해석 말 없음(D89). */
import type { StockChart } from "../api";
import { formatAbsPct, formatDate, formatNum, formatSignedPct } from "../format";
import type { ChartLines } from "./CandleChart";
import { roundHalfUp, type Series } from "./indicators";
import { minuteLabel } from "./liveMath";
import type { Money } from "./money";
import { rangeLabel, TEXT } from "./stockText";
import { SWATCH, type Toggles } from "./toggles";

interface ChartLegendProps {
  money: Money;
  decimals: number;
  chart: StockChart;
  show: Toggles;
  lines: ChartLines;
}

export function Swatch({ color }: { color: string | null }) {
  return <span className="stock-swatch" style={color ? { background: color } : undefined} aria-hidden="true" />;
}

export function has(s: Series): boolean {
  return s.some((v) => v !== null);
}

export default function ChartLegend({ money, decimals, chart, show, lines }: ChartLegendProps) {
  const at = chart.bars.length - 1;
  const num = (v: number | null | undefined, d = decimals) => (v === null || v === undefined ? "–" : formatNum(roundHalfUp(v, d), d));
  const tone = chart.change > 0 ? "up" : chart.change < 0 ? "down" : "flat";
  // 1일(분봉): "09:01보다", 직전 거래일이면 "12월 4일 09:01보다"
  const firstDay = chart.interval === "min" ? minuteLabel(chart.first.date, chart.today !== false) : formatDate(chart.first.date, true);

  const chips: { key: string; color: string | null; name: string; value: string }[] = [];
  for (const m of lines.ma) {
    if (show[m.key] && has(m.values)) chips.push({ key: m.key, color: SWATCH[m.key], name: TEXT.maAria(Number(m.key.slice(2))), value: num(m.values[at]) });
  }
  if (show.bb && has(lines.bb.mid)) {
    chips.push({ key: "bb", color: SWATCH.bb, name: TEXT.bollinger, value: `${num(lines.bb.lower[at])}~${num(lines.bb.upper[at])}` });
  }
  if (show.rsi && has(lines.rsi)) chips.push({ key: "rsi", color: SWATCH.rsi, name: TEXT.rsi, value: num(lines.rsi[at], 2) });
  if (show.macd && has(lines.macd.macd)) chips.push({ key: "macd", color: SWATCH.macd, name: TEXT.macd, value: num(lines.macd.macd[at]) });

  return (
    <div className="stock-legend">
      <p className="stock-change stock-range-line">
        {chart.change === 0 ? (
          <span className="stock-muted" aria-hidden="true">
            {TEXT.same(firstDay)}
          </span>
        ) : (
          <span className="stock-change-visible" aria-hidden="true">
            <span className="sim-nowrap stock-muted">{TEXT.than(firstDay)}</span>
            <span className={`sim-nowrap stock-num ${tone === "up" ? "sim-up" : "sim-down"}`}>
              {money.signed(chart.change)} ({formatSignedPct(chart.change_pct)})
            </span>
          </span>
        )}
        <span className="sim-sr">
          {TEXT.srRange(rangeLabel(chart.range), money.price(Math.abs(chart.change)), formatAbsPct(chart.change_pct), tone)}
        </span>
      </p>
      {chips.length > 0 && (
        <p className="stock-chips" aria-hidden="true">
          {chips.map((c) => (
            <span key={c.key} className="stock-chip">
              <Swatch color={c.color} />
              <span className="stock-muted">{c.name}</span>
              <span className="stock-chip-value">{c.value}</span>
            </span>
          ))}
        </p>
      )}
    </div>
  );
}
