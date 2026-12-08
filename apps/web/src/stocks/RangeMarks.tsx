/** 기간 최고·최저 표시 (S10a.design 6절). 신호가 아니라 보이는 기간의 통계(D81·D104): 그 봉 고가 꼬리 끝 위에
 * "최고 {값}" + 세로 선 6, 저가 꼬리 끝 아래에 세로 선 + "최저 {값}". 캔버스 마커·화살표 모양 안 씀(HTML 덧씌움).
 * 글자가 차트 왼쪽 끝이나 가격 축을 넘으면 봉 쪽으로 붙여 맞춤. 가격 칸 위·아래로 나가면 칸 안 4에 맞춤.
 * 글자가 라이선스 로고(D85, 가격 칸 안에 있을 때만)와 겹치면 선은 봉에 둔 채 글자만 로고 오른쪽으로 민다. 화면 읽기는 차트 aria-label. */
import { useLayoutEffect, useRef, useState } from "react";
import { formatNum } from "../format";
import type { ChartLayout } from "./CandleChart";
import { TEXT } from "./stockText";

interface RangeMarksProps {
  layout: ChartLayout;
  high: number;
  low: number;
  decimals: number;
}

type Align = "center" | "left" | "right";
type Box = ChartLayout["logo"];

/** 글자 칸 [왼, 오] (정렬 기준) */
function span(align: Align, x: number, w: number): [number, number] {
  return align === "left" ? [x, x + w] : align === "right" ? [x - w, x] : [x - w / 2, x + w / 2];
}

function Mark({ kind, x, y, value, plotW, priceH, logo }: { kind: "high" | "low"; x: number; y: number; value: string; plotW: number; priceH: number; logo: Box }) {
  const ref = useRef<HTMLDivElement>(null);
  const [textW, setTextW] = useState(0);
  const [tickH, setTickH] = useState(0);
  const [textH, setTextH] = useState(0);
  const [gap, setGap] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const text = el.querySelector<HTMLElement>(".range-mark-text");
    setTextW(text?.offsetWidth ?? 0);
    setTextH(text?.offsetHeight ?? 0);
    const css = getComputedStyle(el);
    setTickH(parseFloat(css.getPropertyValue("--mark-tick-h")) || 0);
    setGap(parseFloat(css.getPropertyValue("--mark-logo-gap")) || 0);
  }, [value]);

  const w = textW;
  let align: Align = x - w / 2 < 0 ? "left" : x + w / 2 > plotW ? "right" : "center";

  // 꼬리 끝에서 선 + 글자 높이만큼 위(최고)·아래(최저). 칸 밖이면 칸 안 4에 맞춤
  const edge = 4;
  const total = tickH + textH;
  let top = kind === "high" ? y - total : y;
  if (kind === "high" && top < edge) top = edge;
  if (kind === "low" && top + total > priceH - edge) top = priceH - edge - total;

  // 로고와 겹치면 글자만 로고 오른쪽(+ 간격)으로. 선은 봉 자리 그대로
  let shift = 0;
  if (logo && w > 0) {
    const textTop = kind === "high" ? top : top + tickH;
    const [l, r] = span(align, x, w);
    const hit = l < logo.right + gap && r > logo.left - gap && textTop < logo.bottom + gap && textTop + textH > logo.top - gap;
    if (hit) {
      const want = Math.min(logo.right + gap, plotW - w);
      align = "left";
      shift = want - x;
    }
  }

  const cls = `range-mark range-mark--${kind} range-mark--${align}`;
  return (
    <div ref={ref} className={cls} style={{ left: x, top }} aria-hidden="true">
      {kind === "low" && <span className="range-mark-tick" />}
      <span className="range-mark-text" style={shift ? { marginLeft: shift } : undefined}>
        <span className="stock-muted">{kind === "high" ? TEXT.markHigh : TEXT.markLow}</span> <span className="range-mark-value">{value}</span>
      </span>
      {kind === "high" && <span className="range-mark-tick" />}
    </div>
  );
}

export default function RangeMarks({ layout, high, low, decimals }: RangeMarksProps) {
  const { plotW, priceH, logo } = layout;
  return (
    <>
      {layout.high && <Mark kind="high" x={layout.high.x} y={layout.high.y} value={formatNum(high, decimals)} plotW={plotW} priceH={priceH} logo={logo} />}
      {layout.low && <Mark kind="low" x={layout.low.x} y={layout.low.y} value={formatNum(low, decimals)} plotW={plotW} priceH={priceH} logo={logo} />}
    </>
  );
}
