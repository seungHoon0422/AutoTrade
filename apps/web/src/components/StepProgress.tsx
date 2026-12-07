import Button from "./Button";
import "./StepProgress.css";

interface StepProgressProps {
  /** 0부터 */
  current: number;
  total: number;
  backLabel: string;
  onBack: () => void;
  backDisabled?: boolean;
}

/** "이전" + "n / total" + 막대. 진행은 상태 표시라 파랑을 쓰지 않는다. */
export default function StepProgress({ current, total, backLabel, onBack, backDisabled = false }: StepProgressProps) {
  return (
    <div className="step-progress">
      <div className="step-progress-row">
        <Button
          variant="text"
          tone="muted"
          onClick={onBack}
          disabled={backDisabled}
          // 1번 문항: 자리는 유지하고 숨김 (visibility:hidden → 포커스·낭독 대상에서도 빠짐)
          className={current === 0 ? "step-progress-back--hidden" : undefined}
        >
          {backLabel}
        </Button>
        <span className="step-progress-count">
          {current + 1} / {total}
        </span>
      </div>
      <div className="step-progress-bar" aria-hidden="true">
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={i <= current ? "step-progress-seg is-done" : "step-progress-seg"} />
        ))}
      </div>
    </div>
  );
}
