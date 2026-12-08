/** 범위 막대 한 줄 (S10c.design 1절): 라벨 / 저 값 / 막대 + 점 / 고 값. 점 = (값 − 저) / (고 − 저), 고 = 저면 가운데.
 * 막대 --line, 점 --ink-900. 상승·하락색·파랑 없음, 해석 말 없음. 막대는 화면 읽기에서 숨기고 대신 문장 하나. */
import Tooltip from "../components/Tooltip";
import { dotRatio } from "./chartMath";

interface RangeBarProps {
  label: string;
  low: number;
  high: number;
  value: number;
  format: (v: number) => string;
  /** 양 끝 값에 올리면 보일 툴팁(52주: 그 값의 날짜). 없으면 툴팁 없음 */
  lowTip?: string;
  highTip?: string;
  /** 화면 읽기 문장 */
  sr: string;
}

function End({ text, tip, side }: { text: string; tip?: string; side: "low" | "high" }) {
  const el = (
    <span className={`range-end range-end--${side}`} tabIndex={tip ? 0 : undefined}>
      {text}
    </span>
  );
  return tip ? <Tooltip text={tip}>{el}</Tooltip> : el;
}

export default function RangeBar({ label, low, high, value, format, lowTip, highTip, sr }: RangeBarProps) {
  const ratio = dotRatio(value, low, high);
  return (
    <div className="range-row">
      <span className="range-label" aria-hidden="true">
        {label}
      </span>
      <span aria-hidden="true">
        <End text={format(low)} tip={lowTip} side="low" />
      </span>
      <span className="range-bar" aria-hidden="true">
        <span className="range-dot" style={{ left: `${ratio * 100}%` }} />
      </span>
      <span aria-hidden="true">
        <End text={format(high)} tip={highTip} side="high" />
      </span>
      <span className="sim-sr">{sr}</span>
    </div>
  );
}
