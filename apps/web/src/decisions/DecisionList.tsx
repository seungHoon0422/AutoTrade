import { useEffect, useId, useRef } from "react";
import type { Run, Trade } from "../api";
import { formatDate, formatPrice, formatSignedWon, formatWon } from "../format";
import { detailOf } from "./decisions";
import { TEXT } from "./decisionText";

interface Props {
  run: Run;
  /** 펼친 순번. 없거나 범위 밖이면 null */
  openIndex: number | null;
  onToggle: (index: number) => void;
}

/** 매매 건 목록 + 한 건 펼침 + 안내 한 줄 (S4.design 2·3절). 한 번에 하나만 펼친다 */
export default function DecisionList({ run, openIndex, onToggle }: Props) {
  const baseId = useId();
  const openRef = useRef<HTMLLIElement>(null);
  const names = new Map(run.symbols.map((s) => [s.code, s.name || s.code]));

  // 처음 열 때 주소의 t가 있으면 그 줄을 화면 안으로 (focus는 h1 그대로).
  // h1 focus가 먼저 끝나도록 다음 프레임에. 마운트 때 한 번만, 누를 때는 스크롤하지 않는다
  useEffect(() => {
    const frame = requestAnimationFrame(() => openRef.current?.scrollIntoView({ block: "nearest" }));
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <>
      <ol className="dec-list">
        {run.trades.map((trade, i) => {
          const open = i === openIndex;
          const panelId = `${baseId}-${i}`;
          return (
            <li key={i} className="dec-item" ref={open ? openRef : undefined}>
              <button
                type="button"
                className="dec-row"
                aria-expanded={open}
                aria-controls={panelId}
                onClick={() => onToggle(i)}
              >
                <span className="dec-date">{formatDate(trade.date)}</span>{" "}
                <span className="dec-name">{names.get(trade.code) ?? trade.code}</span>{" "}
                <span className="dec-action">{TEXT.action[trade.action] ?? ""}</span>{" "}
                <span className="dec-amount">{formatWon(trade.amount_krw)}</span>
              </button>
              <div id={panelId} className="dec-panel" hidden={!open}>
                {open && <DecisionDetail run={run} trade={trade} />}
              </div>
            </li>
          );
        })}
      </ol>
      <p className="sim-note dec-note">{run.market === "us" ? TEXT.noteUs : TEXT.noteKr}</p>
    </>
  );
}

function sentence(trade: Trade): string | null {
  const r = trade.reason;
  if (trade.action === "buy" && r.position_size_pct !== undefined) {
    return r.entry === "first_day_equal" ? TEXT.buyFirstDay(r.position_size_pct) : TEXT.buy(r.position_size_pct);
  }
  if (trade.action === "stop" && r.stop_loss_pct !== undefined) return TEXT.stop(r.stop_loss_pct);
  if (trade.action === "end") return TEXT.end;
  return null;
}

/** 문장 하나 + 값 몇 개. 목록 금액은 다시 적지 않는다. 상승·하락색은 손익 값에만 */
function DecisionDetail({ run, trade }: { run: Run; trade: Trade }) {
  const d = detailOf(run.trades, trade);
  const text = sentence(trade);
  const price = (v: number) => formatPrice(v, run.market);

  return (
    <>
      {text && <p className="dec-sentence">{text}</p>}
      <dl className="dec-values">
        {d.close !== undefined && <Pair label={TEXT.close} value={price(d.close)} />}
        {d.entry !== undefined && <Pair label={TEXT.entry} value={price(d.entry)} />}
        {d.threshold !== undefined && <Pair label={TEXT.threshold} value={price(d.threshold)} />}
        {d.pnlKrw !== undefined && <PnlPair value={d.pnlKrw} />}
      </dl>
    </>
  );
}

function Pair({ label, value }: { label: string; value: string }) {
  return (
    <div className="dec-pair">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function PnlPair({ value }: { value: number }) {
  const n = Math.round(value);
  const tone = n > 0 ? "sim-up" : n < 0 ? "sim-down" : undefined;
  const spoken = n > 0 ? TEXT.srUp(formatWon(n)) : n < 0 ? TEXT.srDown(formatWon(-n)) : TEXT.srFlat;
  return (
    <div className="dec-pair">
      <dt>{TEXT.pnl}</dt>
      <dd className={tone}>
        <span aria-hidden="true">{formatSignedWon(n)}</span>
        <span className="sim-sr">{spoken}</span>
      </dd>
    </div>
  );
}
