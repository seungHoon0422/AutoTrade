import type { YearRow } from "../api";
import ErrorLine from "../components/ErrorLine";
import { TEXT } from "./simText";

/** 해 버튼 줄 (L1e.design 16절). 모의매매·판단 기록 공용. 버튼 = years 순서 그대로, 개수를 박지 않는다.
 *  current = 칠할 해의 run id(받는 중이면 새 해가 먼저 칠해진다). 고른 해를 다시 누르면 아무것도 안 한다.
 *  failed가 있으면 줄 아래 8에 오류 줄 + 다시 시도(그 해로 다시 요청) */
export default function YearPicker({
  years,
  current,
  onPick,
  failed = null,
}: {
  years: readonly YearRow[];
  current: number;
  onPick: (runId: number) => void;
  failed?: number | null;
}) {
  return (
    <>
      <div className="year-picker" role="group" aria-label={TEXT.yearsLabel}>
        {years.map((y) => {
          const on = y.run_id === current;
          return (
            <button
              key={y.run_id}
              type="button"
              className={on ? "year-btn is-on" : "year-btn"}
              aria-pressed={on}
              onClick={() => !on && onPick(y.run_id)}
            >
              {y.window}
            </button>
          );
        })}
      </div>
      {failed !== null && (
        <ErrorLine
          className="year-error"
          message={TEXT.error}
          retryLabel={TEXT.retry}
          onRetry={() => onPick(failed)}
        />
      )}
    </>
  );
}
