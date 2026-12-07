import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import Button from "../components/Button";
import { formatPct, formatWon } from "../format";
import { TEXT } from "./agentText";
import { parseAmountMan, type Money } from "./money";

interface MoneyBlockProps {
  money: Money;
  /** 최대 보유 종목 수 */
  positions: number;
  /** 현재 기준 금액(만 원) */
  amountMan: number;
  /** "적용" — 화면 state만 바꾼다. 저장 없음 */
  onApply: (amountMan: number) => void;
}

/** "{금액}을 맡기면" + 금액 변경 + 모두 손절 시 + 투자·현금 막대. */
export default function MoneyBlock({ money, positions, amountMan, onApply }: MoneyBlockProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const returnFocus = useRef(false);
  const headingId = useId();
  const hintId = useId();
  const changeId = useId(); // Button은 ref를 넘기지 않으므로 id로 focus

  const valid = parseAmountMan(draft);
  const base = formatWon(money.base);
  const invest = formatWon(money.invest);
  const cash = formatWon(money.cash);

  useEffect(() => {
    if (editing) {
      inputRef.current?.focus();
      inputRef.current?.select();
    } else if (returnFocus.current) {
      returnFocus.current = false;
      document.getElementById(changeId)?.focus();
    }
  }, [editing, changeId]);

  function open() {
    setDraft(String(amountMan));
    setEditing(true);
  }

  function close() {
    returnFocus.current = true;
    setEditing(false);
  }

  function apply() {
    if (valid === null) return;
    onApply(valid);
    close();
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter") {
      e.preventDefault();
      apply();
    } else if (e.key === "Escape") {
      e.preventDefault();
      close();
    }
  }

  return (
    <section className="agent-money" aria-labelledby={headingId}>
      <div className="agent-h2-row">
        <h2 id={headingId} className="agent-h2">
          {TEXT.moneyHeading(base)}
        </h2>
        {!editing && (
          <Button id={changeId} variant="text" onClick={open}>
            {TEXT.moneyChange}
          </Button>
        )}
      </div>

      {editing ? (
        <div className="agent-edit">
          <div className="agent-edit-row">
            <span className="agent-edit-field">
              <input
                ref={inputRef}
                className="agent-edit-input"
                type="text"
                inputMode="numeric"
                autoComplete="off"
                maxLength={6}
                aria-label={TEXT.editLabel}
                aria-describedby={hintId}
                value={draft}
                onChange={(e) => setDraft(e.target.value.replace(/\D/g, ""))}
                onKeyDown={onKeyDown}
              />
              <span className="agent-edit-unit">{TEXT.editUnit}</span>
            </span>
            <Button variant="text" onClick={apply} disabled={valid === null}>
              {TEXT.editApply}
            </Button>
            <Button variant="text" tone="muted" onClick={close}>
              {TEXT.editCancel}
            </Button>
          </div>
          <p id={hintId} className="agent-note agent-edit-hint">
            {TEXT.editHint}
          </p>
        </div>
      ) : (
        <p className="agent-note">{TEXT.moneyNote}</p>
      )}

      <div className="agent-loss" aria-live="polite" aria-atomic="true">
        <p className="agent-label">{TEXT.allStopLabel(positions)}</p>
        <p className="agent-big">{formatWon(money.all)}</p>
        <p className="agent-label">{TEXT.allStopPct(formatPct(money.lossPct))}</p>
      </div>

      <div className="agent-bar-group">
        <p className="agent-label">{TEXT.barLabel(positions)}</p>
        <div className="agent-bar" role="img" aria-label={TEXT.barAria(invest, cash)}>
          <span className="agent-bar-fill" style={{ width: `${Math.min(money.fill, 1) * 100}%` }} />
        </div>
        <div className="agent-legend" aria-hidden="true">
          <span>
            <span className="agent-legend-label">{TEXT.barInvest}</span>{" "}
            <span className="agent-legend-value">{invest}</span>
          </span>
          <span>
            <span className="agent-legend-label">{TEXT.barCash}</span>{" "}
            <span className="agent-legend-value">{cash}</span>
          </span>
        </div>
      </div>
    </section>
  );
}
