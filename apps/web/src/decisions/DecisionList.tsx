import { useEffect, useId, useRef } from "react";
import type { Run, Trade } from "../api";
import { formatDate, formatNum, formatPrice, formatSignedWon, formatWon } from "../format";
import { costItemsOf } from "../simulation/simText";
import { detailOf } from "./decisions";
import { actionOf, closeLabelOf, noteOf, sentenceOf, TEXT } from "./decisionText";

interface Props {
  run: Run;
  /** 펼친 순번. 없거나 범위 밖이면 null */
  openIndex: number | null;
  onToggle: (index: number) => void;
  /** 숙련: v2 실행이면 줄 끝에 비용 칸이 처음부터 (L1e.design 4절). 줄은 접힌 채 */
  expert?: boolean;
}

/** 매매 건 목록 + 한 건 펼침 + 안내 한 줄 (S4.design 2·3절, L1e2). 한 번에 하나만 펼친다 */
export default function DecisionList({ run, openIndex, onToggle, expert = false }: Props) {
  const baseId = useId();
  const openRef = useRef<HTMLLIElement>(null);
  const names = new Map(run.symbols.map((s) => [s.code, s.name || s.code]));
  const v2 = run.engine_version >= 2;
  const costCell = v2 && expert;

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
          const skip = v2 && trade.action === "skip";
          return (
            <li key={i} className="dec-item" ref={open ? openRef : undefined}>
              <button
                type="button"
                className={costCell ? "dec-row dec-row--cost" : "dec-row"}
                aria-expanded={open}
                aria-controls={panelId}
                onClick={() => onToggle(i)}
              >
                <span className="dec-date">{formatDate(trade.date)}</span>{" "}
                <span className="dec-name">{names.get(trade.code) ?? trade.code}</span>{" "}
                <span className="dec-action">{v2 ? actionOf(trade) : (TEXT.action[trade.action] ?? "")}</span>{" "}
                {skip ? (
                  <span className="dec-amount dec-reason">{TEXT.skipWhy[trade.reason.why ?? ""] ?? ""}</span>
                ) : (
                  <span className="dec-amount">{formatWon(trade.amount_krw)}</span>
                )}
                {costCell && (
                  <>
                    {" "}
                    <span className="dec-cost">
                      {!skip && trade.costs_krw ? TEXT.costCell(formatWon(trade.costs_krw.total)) : ""}
                    </span>
                  </>
                )}
              </button>
              <div id={panelId} className="dec-panel" hidden={!open}>
                {open && <DecisionDetail run={run} trade={trade} />}
              </div>
            </li>
          );
        })}
      </ol>
      <p className="sim-note dec-note">{noteOf(run)}</p>
    </>
  );
}

/** 문장 하나 + 값 몇 개. 목록 금액은 다시 적지 않는다. 상승·하락색은 손익 값에만.
 *  v2: 판단일 종가·판 값·주 수·환율(미국)·비용 항목, 못 산 건은 예산·시가·1주 값 (L1e.design 5절) */
function DecisionDetail({ run, trade }: { run: Run; trade: Trade }) {
  const d = detailOf(run.trades, trade, run.engine_version >= 2);
  const day = (iso: string) => formatDate(iso);
  const text = sentenceOf(run, trade, day);
  const price = (v: number) => formatPrice(v, run.market);
  const fxRate = run.market === "us" ? d.fxRate : undefined; // 국내엔 환율 줄이 없다

  return (
    <>
      {text && <p className="dec-sentence">{text}</p>}
      <dl className="dec-values">
        {d.close !== undefined && <Pair label={closeLabelOf(d.closeDate, day)} value={price(d.close)} />}
        {d.sold !== undefined && <Pair label={TEXT.sold} value={price(d.sold)} />}
        {d.entry !== undefined && <Pair label={TEXT.entry} value={price(d.entry)} />}
        {d.threshold !== undefined && <Pair label={TEXT.threshold} value={price(d.threshold)} />}
        {d.budget !== undefined && <Pair label={TEXT.budget} value={formatWon(d.budget)} />}
        {d.open !== undefined && d.openDate && <Pair label={TEXT.openOn(day(d.openDate))} value={price(d.open)} />}
        {d.shares !== undefined && <Pair label={TEXT.shares} value={TEXT.sharesValue(formatNum(d.shares, 0))} />}
        {fxRate !== undefined && <Pair label={TEXT.fxRate} value={TEXT.fxRateValue(formatNum(fxRate, 2))} />}
        {d.oneShareKrw !== undefined && run.market === "us" && (
          <Pair label={TEXT.oneShare} value={formatWon(d.oneShareKrw)} />
        )}
        {d.costs && <CostPairs market={run.market} costs={d.costs} />}
        {d.pnlKrw !== undefined && <PnlPair value={d.pnlKrw} />}
      </dl>
    </>
  );
}

function Pair({ label, value, sub = false }: { label: string; value: string; sub?: boolean }) {
  return (
    <div className={sub ? "dec-pair dec-pair--sub" : "dec-pair"}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

/** 비용 합계 + 0보다 큰 항목만 (이름은 모의매매 비용 표와 같다). 합계 0이면 항목 없이 0 원 */
function CostPairs({ market, costs }: { market: string; costs: Record<string, number> }) {
  return (
    <>
      <Pair label={TEXT.cost} value={formatWon(costs.total)} />
      {costs.total > 0 &&
        costItemsOf(market, costs)
          .filter((item) => item.won > 0)
          .map((item) => <Pair key={item.label} label={item.label} value={formatWon(item.won)} sub />)}
    </>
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
