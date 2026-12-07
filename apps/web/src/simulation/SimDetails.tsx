import { useId, useState } from "react";
import { Link } from "react-router-dom";
import type { Run } from "../api";
import Button from "../components/Button";
import { formatDate } from "../format";
import { PROPOSALS_PATH } from "../proposals/proposalText";
import { TEXT } from "./simText";

/** 종목과 규칙 펼치기 + 판단 기록 링크(S4) + 제안 링크(S5a 기다림, S5c 자동으로 바뀜. 있을 때만).
 * 숙련은 펼친 채, 입문·중급은 접힌 채 시작. 상태 저장 없음 (S3a.design 2-3) */
export default function SimDetails({
  run,
  initiallyOpen,
  proposalLink = null,
}: {
  run: Run;
  initiallyOpen: boolean;
  /** 제안 화면 링크 글자. 없으면 null */
  proposalLink?: string | null;
}) {
  const [open, setOpen] = useState(initiallyOpen);
  const panelId = useId();
  const { period, strategy, symbols } = run;
  const startDay = formatDate(period.start);
  const allIn = strategy.position_size_pct * strategy.max_positions >= 100;

  return (
    <div className="sim-details">
      <div className="sim-details-bar">
        <Button variant="text" aria-expanded={open} aria-controls={panelId} onClick={() => setOpen((v) => !v)}>
          {open ? TEXT.detailsHide : TEXT.detailsShow}
        </Button>
        <Link to={`/decisions?run=${run.id}`} className="btn btn--text btn--blue">
          {TEXT.decisionsLink}
        </Link>
        {proposalLink && (
          <Link to={PROPOSALS_PATH} className="btn btn--text btn--blue">
            {proposalLink}
          </Link>
        )}
      </div>
      <div id={panelId} className="sim-details-panel" hidden={!open}>
        <p className="sim-note">{TEXT.symbolsLine(formatDate(period.start, true), symbols.length)}</p>
        <table className="basis-table agent-table--locked">
          <tbody>
            {symbols.map((s) => (
              <tr key={s.code}>
                <th scope="row">{s.name || s.code}</th>
                <td>
                  {s.stopped_on
                    ? TEXT.stoppedOn(formatDate(s.stopped_on))
                    : TEXT.heldUntil(formatDate(run.evaluated_on))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="sim-rule">
          {allIn
            ? TEXT.ruleBuyAll(startDay, strategy.position_size_pct)
            : TEXT.ruleBuy(startDay, strategy.position_size_pct)}
        </p>
        <p className="sim-rule sim-rule--next">{TEXT.ruleStop(strategy.stop_loss_pct)}</p>
        <p className="sim-note sim-locked">{TEXT.locked}</p>
      </div>
    </div>
  );
}
