import "./ModeBadge.css";

/** S0은 모의만. 실전("live")은 S8에서 추가한다. */
export type Mode = "paper";

const LABEL: Record<Mode, { text: string; title: string }> = {
  paper: { text: "모의", title: "실제 돈으로는 주문하지 않아요" },
};

export default function ModeBadge({ mode }: { mode: Mode }) {
  const { text, title } = LABEL[mode];
  return (
    <span className="mode-badge" title={title}>
      {text}
    </span>
  );
}
