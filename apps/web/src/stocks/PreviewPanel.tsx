/** 종목 메인 미리보기 (S12d.design, 1280 이상만): 이름 → 가격·전날 대비 → 기준 시각 → 1일·52주 범위 → 시가·거래량 | 거래대금·시가총액
 * → 3개월 차트(남는 높이). 값은 상세 머리와 같은 식(liveMath.previewView). 응답 전·늦음·실패면 표 값만, 나머지 칸 빔(라벨·높이 유지).
 * 고가·저가는 1일 범위 양 끝(같은 값 두 번 안 보임). 사실 숫자만, 해석 말 없음. */
import { Link } from "react-router-dom";
import type { BoardPreview, BoardRow, Market } from "../api";
import { formatCount, formatDate, formatEok, formatNum, formatPrice, formatSignedPct } from "../format";
import { clock, previewView } from "./liveMath";
import PreviewChart from "./PreviewChart";
import RangeBar from "./RangeBar";
import { TEXT, type ChartType } from "./stockText";

interface PreviewPanelProps {
  market: Market;
  /** 고른 종목의 표 행 (응답 전에도 바로 보이는 값) */
  row: BoardRow | null;
  decimals: number;
  type: ChartType;
  /** 받은 미리보기. 없으면 표 값만 */
  preview: BoardPreview | null;
}

export default function PreviewPanel({ market, row, decimals, type, preview }: PreviewPanelProps) {
  if (!row) return <aside className="preview" aria-label={TEXT.previewLabel} />;
  const p = preview && preview.code === row.code ? preview : null;
  const v = previewView(row, p);
  const n = (x: number) => formatNum(x, decimals);
  const tone = (x: number | null) => (x === null || x === 0 ? "" : x > 0 ? "sim-up" : "sim-down");
  const signed = (x: number) => `${x > 0 ? "+" : ""}${n(x)}`;
  const time = v.at ? clock(v.at, Date.now()) : null;
  const money = (x: number) => formatPrice(x, market);
  const cap = v.cap === null ? "" : market === "us" ? TEXT.usd(formatEok(v.cap)) : formatEok(v.cap);
  const nums: [string, string][] = [
    [TEXT.open, v.open === null ? "" : n(v.open)],
    [TEXT.amount, v.amount === null ? "" : formatEok(v.amount)],
    [TEXT.volume, v.volume === null ? "" : formatCount(v.volume)],
    [TEXT.marketCap, cap],
  ];
  return (
    <aside className="preview" aria-label={TEXT.previewLabel}>
      <p className="preview-name">
        <Link to={`/stocks/${market}/${encodeURIComponent(row.code)}`} className="preview-link">
          {row.name}
        </Link>
        <span className="preview-code">{row.code}</span>
      </p>
      <p className="preview-price">
        <span className="preview-value">{n(v.price)}</span>
        {v.pct !== null && (
          <span className={`preview-pct ${tone(v.pct)}`}>
            {v.change !== null ? `${signed(v.change)} (${formatSignedPct(v.pct)})` : formatSignedPct(v.pct)}
          </span>
        )}
      </p>
      <p className="preview-time">{time ? TEXT.asOf(time) : ""}</p>
      <div className="preview-ranges">
        {v.day ? (
          <RangeBar
            label={TEXT.range1d}
            low={v.day.low}
            high={v.day.high}
            value={v.price}
            format={n}
            sr={TEXT.srRange1d(money(v.day.low), money(v.day.high))}
          />
        ) : (
          <EmptyRange label={TEXT.range1d} />
        )}
        {v.w52 ? (
          <RangeBar
            label={TEXT.range52w}
            low={v.w52.low.price}
            high={v.w52.high.price}
            value={v.price}
            format={n}
            lowTip={formatDate(v.w52.low.date, true)}
            highTip={formatDate(v.w52.high.date, true)}
            sr={TEXT.srRange52w(money(v.w52.low.price), money(v.w52.high.price))}
          />
        ) : (
          <EmptyRange label={TEXT.range52w} />
        )}
      </div>
      <dl className="preview-nums">
        {nums.map(([label, value]) => (
          <div key={label} className="preview-num">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <PreviewChart decimals={decimals} type={type} bars={v.bars} />
    </aside>
  );
}

/** 값이 아직 없을 때: 라벨만, 줄 높이 유지 */
function EmptyRange({ label }: { label: string }) {
  return (
    <div className="range-row" aria-hidden="true">
      <span className="range-label">{label}</span>
    </div>
  );
}
