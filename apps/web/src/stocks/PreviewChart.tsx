/** 종목 메인 미리보기 (S10b.design 1절, 1280 이상만): 종목명(링크)·코드 / 현재가·등락률 / 3개월 일봉.
 * 1·2줄은 표 값으로 바로, 차트는 받으면 바로 교체(그동안 앞 차트 유지). 늦거나 실패하면 차트 자리만 빔, 문구 없음.
 * 입문 = 선, 중급·숙련 = 캔들. 지표·거래량·십자선·상자 없음. 차트 값은 표에 있어 화면 읽기에서 숨김. */
import { lazy, Suspense, useMemo } from "react";
import { Link } from "react-router-dom";
import type { BoardRow, Candle, Market } from "../api";
import { formatNum, formatSignedPct } from "../format";
import type { ChartLines } from "./CandleChart";
import { TEXT, type ChartType } from "./stockText";
import { defaultToggles } from "./toggles";

const CandleChart = lazy(() => import("./CandleChart"));

const NO_LINES: ChartLines = { ma: [], bb: { upper: [], mid: [], lower: [] }, rsi: [], macd: { macd: [], signal: [], hist: [] } };
const NO_SHOW = { ...defaultToggles("beginner"), volume: false };
const noop = () => {};

interface PreviewChartProps {
  market: Market;
  row: BoardRow | null;
  decimals: number;
  type: ChartType;
  /** 받은 3개월 일봉. null이면 차트 자리만 빔 */
  bars: Candle[] | null;
}

export default function PreviewChart({ market, row, decimals, type, bars }: PreviewChartProps) {
  const tone = useMemo(() => {
    if (!bars || bars.length < 2) return "flat" as const;
    const d = bars[bars.length - 1][4] - bars[0][4];
    return d > 0 ? ("up" as const) : d < 0 ? ("down" as const) : ("flat" as const);
  }, [bars]);
  if (!row) return <aside className="preview" aria-label={TEXT.previewLabel} />;
  const pct = row.change_pct;
  const pctTone = pct === null || pct === 0 ? "" : pct > 0 ? "sim-up" : "sim-down";
  return (
    <aside className="preview" aria-label={TEXT.previewLabel}>
      <p className="preview-name">
        <Link to={`/stocks/${market}/${encodeURIComponent(row.code)}`} className="preview-link">
          {row.name}
        </Link>
        <span className="preview-code">{row.code}</span>
      </p>
      <p className="preview-price">
        <span className="preview-value">{formatNum(row.price, decimals)}</span>
        {pct !== null && <span className={`preview-pct ${pctTone}`}>{formatSignedPct(pct)}</span>}
      </p>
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
    </aside>
  );
}
