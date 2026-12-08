/** 차트 위 범례 3줄 (S9a.design 1절 "범례 줄"). 올려 보기 땐 같은 자리 값만 그 봉으로 바뀐다(말풍선 없음).
 * 줄 수는 켠 지표로만 정해지고 올려 보기로 안 바뀐다. 값만, 해석 말 없음(D89). */
import type { Candle, ChartInterval, ChartRange, StockChart } from "../api";
import { formatAbsPct, formatCount, formatDate, formatNum, formatSignedPct } from "../format";
import type { ChartLines } from "./CandleChart";
import { roundHalfUp, type Series } from "./indicators";
import type { Money } from "./money";
import { longRange, rangeLabel, TEXT } from "./stockText";
import type { Toggles } from "./toggles";

interface ChartLegendProps {
  money: Money;
  decimals: number;
  chart: StockChart;
  range: ChartRange;
  interval: ChartInterval;
  show: Toggles;
  hasVolume: boolean;
  lines: ChartLines;
  /** 올려 보는 봉 순번, 없으면 null(마지막 봉 값) */
  hover: number | null;
}

const DASH = "–";

function Swatch({ color }: { color: string }) {
  return <span className="stock-legend-swatch" style={{ background: color }} aria-hidden="true" />;
}

function has(s: Series): boolean {
  return s.some((v) => v !== null);
}

/** 봉 날짜: 일봉 "2026년 3월 17일", 주봉 "2026년 3월 16일 주", 월봉 "2026년 3월". 연도는 375에서 숨길 수 있게 따로 */
function BarDate({ day, interval, keepYear }: { day: string; interval: ChartInterval; keepYear: boolean }) {
  const [y, m] = day.split("-").map(Number);
  if (interval === "m") return <span className="sim-nowrap">{TEXT.month(y, m)}</span>;
  const md = formatDate(day);
  return (
    <span className="sim-nowrap">
      <span className={keepYear ? undefined : "stock-legend-year"}>{y}년 </span>
      {interval === "w" ? TEXT.week(md) : md}
    </span>
  );
}

export default function ChartLegend({ money, decimals, chart, range, interval, show, hasVolume, lines, hover }: ChartLegendProps) {
  const bars = chart.bars;
  const at = hover ?? bars.length - 1;
  const num = (v: number | null | undefined, d = decimals) => (v === null || v === undefined ? DASH : formatNum(roundHalfUp(v, d), d));
  const tone = chart.change > 0 ? "up" : chart.change < 0 ? "down" : "flat";
  const firstDay = formatDate(chart.first.date, true);

  // 1줄: 가격
  let line1;
  if (hover !== null && bars[hover]) {
    const b: Candle = bars[hover];
    const item = (cls: string, name: string, value: string) => (
      <span className={`stock-legend-item ${cls}`}>
        <span className="stock-muted">{name}</span> <span className="stock-legend-value">{value}</span>
      </span>
    );
    line1 = (
      <span className="stock-legend-ohlc" aria-hidden="true">
        <span className="stock-legend-item lg-date stock-muted">
          <BarDate day={b[0]} interval={interval} keepYear={longRange(range)} />
        </span>
        {item("lg-open", TEXT.open, formatNum(b[1], decimals))}
        {item("lg-high", TEXT.high, formatNum(b[2], decimals))}
        {item("lg-low", TEXT.low, formatNum(b[3], decimals))}
        {item("lg-close", TEXT.close, formatNum(b[4], decimals))}
        {show.volume && hasVolume && b[5] !== null && item("lg-vol", TEXT.volume, formatCount(b[5]))}
        <span className="lg-break" />
      </span>
    );
  } else if (chart.change === 0) {
    line1 = (
      <span className="stock-muted" aria-hidden="true">
        {TEXT.same(firstDay)}
      </span>
    );
  } else {
    line1 = (
      <span className="stock-change-visible" aria-hidden="true">
        <span className="sim-nowrap stock-muted">{TEXT.than(firstDay)}</span>
        <span className={`sim-nowrap stock-num ${tone === "up" ? "sim-up" : "sim-down"}`}>
          {money.signed(chart.change)} ({formatSignedPct(chart.change_pct)})
        </span>
      </span>
    );
  }

  // 2줄: 가격 칸에 겹친 선
  const mas = lines.ma.filter((m) => show[m.key] && has(m.values));
  const bbOn = show.bb && has(lines.bb.mid);
  // 3줄: 아래 칸
  const rsiOn = show.rsi && has(lines.rsi);
  const macdOn = show.macd && has(lines.macd.macd);

  return (
    <div className="stock-legend">
      <p className="stock-change stock-range-line">
        {line1}
        <span className="sim-sr">
          {TEXT.srRange(rangeLabel(range), money.price(Math.abs(chart.change)), formatAbsPct(chart.change_pct), tone)}
        </span>
      </p>
      {(mas.length > 0 || bbOn) && (
        <p className="stock-legend-line" aria-hidden="true">
          {mas.map((m, i) => (
            <span key={m.key} className="stock-legend-item">
              <Swatch color={`var(--ind-${m.key})`} />
              <span className="stock-muted">{i === 0 ? `${TEXT.ma} ${m.key.slice(2)}` : m.key.slice(2)}</span>{" "}
              <span className="stock-legend-value">{num(m.values[at])}</span>
            </span>
          ))}
          {bbOn && (
            <span className="stock-legend-item">
              <Swatch color="var(--ink-500)" />
              <span className="stock-muted">{TEXT.bollinger}</span>{" "}
              <span className="stock-legend-value">
                {num(lines.bb.upper[at])} {num(lines.bb.mid[at])} {num(lines.bb.lower[at])}
              </span>
            </span>
          )}
        </p>
      )}
      {(rsiOn || macdOn) && (
        <p className="stock-legend-line" aria-hidden="true">
          {rsiOn && (
            <span className="stock-legend-item">
              <span className="stock-muted">{TEXT.rsi}</span> <span className="stock-legend-value">{num(lines.rsi[at], 2)}</span>
            </span>
          )}
          {macdOn && (
            <>
              <span className="stock-legend-item">
                <span className="stock-muted">{TEXT.macd}</span>{" "}
                <span className="stock-legend-value">{num(lines.macd.macd[at])}</span>
              </span>
              <span className="stock-legend-item">
                <span className="stock-muted">{TEXT.signal}</span>{" "}
                <span className="stock-legend-value">{num(lines.macd.signal[at])}</span>
              </span>
              <span className="stock-legend-item">
                <span className="stock-muted">{TEXT.hist}</span>{" "}
                <span className="stock-legend-value">{num(lines.macd.hist[at])}</span>
              </span>
            </>
          )}
        </p>
      )}
    </div>
  );
}
