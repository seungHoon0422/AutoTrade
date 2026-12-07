import { useEffect, useRef, useState, type PointerEvent } from "react";
import "./LineChart.css";

export type LineTone = "up" | "down" | "flat";

interface LineChartProps {
  /** 그릴 값, 왼쪽부터. 줄이지 않고 전부 그린다 */
  values: number[];
  /** 선 색: up --up / down --down / flat --ink-500. 브랜드 파랑은 쓰지 않는다 */
  tone: LineTone;
  /** 점선 하나를 그을 값(예: 처음 값). 없으면 점선 없음 */
  baseline?: number | null;
  /** svg aria-label. 안쪽 요소는 화면 읽기에서 숨긴다 */
  label: string;
  /** 올려 보기: 가장 가까운 점의 순번, 손을 떼면 null. 안 넘기면 올려 보기 없음(홈 작은 그래프) */
  onPoint?: (index: number | null) => void;
}

/** 직접 그린 선 차트. 축·눈금·격자·범례 없음. 값만 알고 무엇의 값인지는 모른다(종목 화면, 수익 곡선 공용).
 * 폭과 높이는 ResizeObserver로 재서 그 크기로 좌표를 계산한다(늘이기 없음). 위아래 여백은 CSS. */
export default function LineChart({ values, tone, baseline = null, label, onPoint }: LineChartProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const measure = () => {
      const r = el.getBoundingClientRect();
      setSize((s) => (s.w === r.width && s.h === r.height ? s : { w: r.width, h: r.height }));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // 값이 바뀌면(기간 변경) 올려 보던 점은 지운다
  useEffect(() => {
    setActive(null);
  }, [values]);

  const n = values.length;
  const { w, h } = size;
  let min = Infinity;
  let max = -Infinity;
  for (const v of values) {
    if (v < min) min = v;
    if (v > max) max = v;
  }
  const x = (i: number) => (n > 1 ? (i / (n - 1)) * w : w / 2);
  const y = (v: number) => (max > min ? h - ((v - min) / (max - min)) * h : h / 2);

  let path = "";
  if (n > 1 && w > 0) {
    const parts: string[] = [];
    for (let i = 0; i < n; i++) parts.push(`${i ? "L" : "M"}${x(i).toFixed(1)} ${y(values[i]).toFixed(1)}`);
    path = parts.join("");
  }

  function pick(e: PointerEvent<SVGSVGElement>) {
    if (!onPoint || n === 0 || w === 0) return;
    const r = e.currentTarget.getBoundingClientRect();
    const ratio = Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1);
    const i = n > 1 ? Math.round(ratio * (n - 1)) : 0;
    if (i !== active) {
      setActive(i);
      onPoint?.(i);
    }
  }

  function clear() {
    if (active === null) return;
    setActive(null);
    onPoint?.(null);
  }

  const cls = `line-chart line-chart--${tone}`;
  return (
    <div className={cls}>
      <svg
        ref={svgRef}
        className="line-chart-svg"
        role="img"
        aria-label={label}
        onPointerMove={pick}
        onPointerDown={pick}
        onPointerLeave={clear}
        onPointerCancel={clear}
        onPointerUp={(e) => e.pointerType !== "mouse" && clear()}
      >
        {w > 0 && (
          <g aria-hidden="true">
            {n > 1 && baseline !== null && (
              <line className="line-chart-base" x1={0} x2={w} y1={y(baseline)} y2={y(baseline)} />
            )}
            {n > 1 && <path className="line-chart-line" d={path} />}
            {n === 1 && <circle className="line-chart-single" cx={x(0)} cy={y(values[0])} />}
            {active !== null && n > 1 && (
              <>
                <line className="line-chart-cursor" x1={x(active)} x2={x(active)} y1={0} y2={h} />
                <circle className="line-chart-dot" cx={x(active)} cy={y(values[active])} />
              </>
            )}
          </g>
        )}
      </svg>
    </div>
  );
}
