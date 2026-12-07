import { Link } from "react-router-dom";
import type { StockRelation } from "../api";
import { formatDate } from "../format";
import { TEXT } from "./stockText";

/** 내 에이전트와의 관계 한 줄 (D75). 기록이 있으면 기록 문장, 없고 고를 수 있으면 그 문장. 둘 다 아니면 없음. */
export default function RelationLine({ relation }: { relation: StockRelation }) {
  let sentence: string | null = null;
  let link: { to: string; label: string } | null = null;

  const run = relation.run;
  const buy = run?.trades.find((t) => t.action === "buy");
  if (run && buy) {
    const last = run.trades[run.trades.length - 1];
    const year = Number(run.period.start.slice(0, 4));
    const bought = formatDate(buy.date);
    sentence =
      last.action === "stop"
        ? TEXT.relStopped(year, bought, formatDate(last.date))
        : last.action === "end"
          ? TEXT.relHeld(year, bought)
          : TEXT.relBought(year, bought);
    link = { to: `/decisions?run=${run.id}&t=${last.t}`, label: TEXT.relLink(formatDate(last.date)) };
  } else if (relation.candidate) {
    sentence = TEXT.relCandidate(Number(relation.universe_as_of.slice(0, 4)));
  }
  if (!sentence) return null;

  return (
    <div className="stock-relation">
      <p className="stock-relation-text">{sentence}</p>
      {link && (
        <Link className="stock-relation-link" to={link.to}>
          {link.label}
        </Link>
      )}
    </div>
  );
}
