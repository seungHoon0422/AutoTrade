/** 차트 정보 상자 (S10a.design 5절). 그 봉의 날짜, 시가·고가·저가·종가(선 모드는 종가만), 전날 대비, 거래량, 켠 지표.
 * 줄마다 라벨 왼쪽·값 오른쪽. 값이 그 봉에서 안 나오는 지표는 줄을 남기고 "–"(상자 크기 안 바뀜).
 * 1280: 세로는 가격 칸 위 8 고정, 가로는 십자선 오른쪽 16(가격 축을 넘으면 왼쪽). 767px 이하: 손가락 반대쪽 위 구석.
 * 화면 읽기에서 숨긴다(숫자는 시세 표·일별 시세에). 레이아웃 자리 없음(absolute, pointer-events: none). */
import { useMemo, type ReactNode } from "react";
import type { ChartInterval, StockChart } from "../api";
import { MOBILE, useMedia } from "../components/useMedia";
import { formatCount, formatDate, formatNum, formatSignedPct } from "../format";
import type { ChartHover, ChartLayout, ChartLines } from "./CandleChart";
import { has, Swatch } from "./ChartLegend";
import { barChange, boxLeft } from "./chartMath";
import { roundHalfUp } from "./indicators";
import { minuteLabel } from "./liveMath";
import { TEXT, type ChartType } from "./stockText";
import { SWATCH, type Toggles } from "./toggles";

interface HoverBoxProps {
  chart: StockChart;
  type: ChartType;
  decimals: number;
  show: Toggles;
  hasVolume: boolean;
  lines: ChartLines;
  hover: ChartHover;
  layout: ChartLayout;
  /** 오늘 진행 중인 봉의 날짜: 그 봉이면 첫 줄 끝에 "장 중" */
  liveDay?: string | null;
}

const DASH = "–";

/** 봉 날짜: 일봉 "2026년 3월 17일", 주봉 "2026년 3월 16일 주", 월봉 "2026년 3월", 분봉 "HH:MM"(직전 거래일이면 "M월 D일 HH:MM") */
function barDate(day: string, interval: ChartInterval | "min", today: boolean): string {
  if (interval === "min") return minuteLabel(day, today);
  const [y, m] = day.split("-").map(Number);
  if (interval === "m") return TEXT.month(y, m);
  const full = formatDate(day, true);
  return interval === "w" ? TEXT.week(full) : full;
}

function Row({ label, color, value, muted, tone }: { label: string; color?: string | null; value: ReactNode; muted?: boolean; tone?: string }) {
  return (
    <div className="hover-row">
      <span className="hover-label">
        {color !== undefined && <Swatch color={color} />}
        {label}
      </span>
      <span className={`hover-value${muted ? " stock-muted" : ""}${tone ? ` ${tone}` : ""}`}>{value}</span>
    </div>
  );
}

export default function HoverBox({ chart, type, decimals, show, hasVolume, lines, hover, layout, liveDay = null }: HoverBoxProps) {
  const mobile = useMedia(MOBILE);
  const boxW = useMemo(
    () => parseFloat(getComputedStyle(document.documentElement).getPropertyValue(mobile ? "--hover-box-w-sm" : "--hover-box-w")),
    [mobile],
  );
  const gap = useMemo(() => parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--sp-4")), []);
  const edge = useMemo(() => parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--sp-2")), []);

  const i = hover.index;
  const b = chart.bars[i];
  if (!b) return null;
  const n = (v: number | null | undefined, d = decimals) => (v === null || v === undefined ? DASH : formatNum(roundHalfUp(v, d), d));

  const ch = barChange(chart.bars, i, decimals);
  let change: ReactNode = DASH;
  let tone: string | undefined;
  if (ch) {
    tone = ch.change > 0 ? "sim-up" : ch.change < 0 ? "sim-down" : undefined;
    change = `${ch.change > 0 ? "+" : ""}${formatNum(ch.change, decimals)} (${formatSignedPct(ch.pct)})`;
  }

  const ind: ReactNode[] = [];
  for (const m of lines.ma) {
    if (show[m.key] && has(m.values)) ind.push(<Row key={m.key} label={TEXT.maAria(Number(m.key.slice(2)))} color={SWATCH[m.key]} value={n(m.values[i])} muted={m.values[i] === null} />);
  }
  if (show.bb && has(lines.bb.mid)) {
    ind.push(<Row key="bbu" label={TEXT.bbUpper} color={SWATCH.bb} value={n(lines.bb.upper[i])} muted={lines.bb.upper[i] === null} />);
    ind.push(<Row key="bbm" label={TEXT.bbMid} color={SWATCH.bb} value={n(lines.bb.mid[i])} muted={lines.bb.mid[i] === null} />);
    ind.push(<Row key="bbl" label={TEXT.bbLower} color={SWATCH.bb} value={n(lines.bb.lower[i])} muted={lines.bb.lower[i] === null} />);
  }
  if (show.rsi && has(lines.rsi)) ind.push(<Row key="rsi" label={TEXT.rsi} color={SWATCH.rsi} value={n(lines.rsi[i], 2)} muted={lines.rsi[i] === null} />);
  if (show.macd && has(lines.macd.macd)) {
    const { macd, signal, hist } = lines.macd;
    ind.push(<Row key="macd" label={TEXT.macd} color={SWATCH.macd} value={n(macd[i])} muted={macd[i] === null} />);
    ind.push(<Row key="sig" label={TEXT.signal} color={null} value={n(signal[i])} muted={signal[i] === null} />);
    ind.push(<Row key="hist" label={TEXT.hist} color={null} value={n(hist[i])} muted={hist[i] === null} />);
  }

  let left: number;
  if (mobile) left = hover.x > layout.plotW / 2 ? edge : layout.plotW - edge - boxW;
  else left = boxLeft(hover.x, boxW, layout.plotW, gap);

  return (
    <div className="hover-box" style={{ left }} aria-hidden="true">
      <p className="hover-date">
        {barDate(b[0], chart.interval, chart.today !== false)}
        {chart.interval === "d" && liveDay === b[0] && <span className="stock-muted"> {TEXT.inProgress}</span>}
      </p>
      {type === "candle" && (
        <>
          <Row label={TEXT.open} value={n(b[1])} />
          <Row label={TEXT.high} value={n(b[2])} />
          <Row label={TEXT.low} value={n(b[3])} />
        </>
      )}
      <Row label={TEXT.close} value={n(b[4])} />
      <Row label={TEXT.prevDiff} value={change} muted={!ch} tone={tone} />
      {show.volume && hasVolume && <Row label={TEXT.volume} value={b[5] === null ? DASH : formatCount(b[5])} muted={b[5] === null} />}
      {ind.length > 0 && <div className="hover-sep" />}
      {ind}
    </div>
  );
}
