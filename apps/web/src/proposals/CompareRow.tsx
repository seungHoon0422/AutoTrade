import { forwardRef, useId } from "react";
import type { Proposal, Summary } from "../api";
import { formatAbsPct, formatSignedPct, formatSignedWon, formatWon } from "../format";
import { TEXT as SIM_TEXT } from "../simulation/simText";
import { capitalOf, shortfall } from "./compare";
import { TEXT } from "./proposalText";

/** 한 칸: 열 제목, 최종 금액, 손익(원, %). 두 칸 글자 크기·굵기·색이 같다. 색은 손익 숫자에만 (S5b.design 2절) */
export function Cell({ label, summary }: { label: string; summary: Summary }) {
  const id = useId();
  const { final_krw, pnl_krw, pnl_pct } = summary;
  const tone = pnl_krw > 0 ? "prop-compare-pnl sim-up" : pnl_krw < 0 ? "prop-compare-pnl sim-down" : "prop-compare-pnl";
  // 원과 %의 부호는 원 금액 기준으로 맞춘다 (S3a SimResult와 같다)
  const pct = pnl_krw === 0 ? 0 : Math.sign(pnl_krw) * Math.abs(pnl_pct);
  const spoken =
    pnl_krw > 0
      ? SIM_TEXT.srUp(formatWon(pnl_krw), formatAbsPct(pnl_pct))
      : pnl_krw < 0
        ? SIM_TEXT.srDown(formatWon(-pnl_krw), formatAbsPct(pnl_pct))
        : SIM_TEXT.srFlat;
  return (
    <div role="group" aria-labelledby={id} className="prop-compare-cell">
      <p id={id} className="prop-compare-label">
        {label}
      </p>
      <p className="prop-compare-final">{formatWon(final_krw)}</p>
      <p className={tone}>
        <span aria-hidden="true">
          <span className="sim-nowrap">{formatSignedWon(pnl_krw)}</span>{" "}
          <span className="sim-nowrap">({formatSignedPct(pct)})</span>
        </span>
        <span className="sim-sr">{spoken}</span>
      </p>
    </div>
  );
}

interface CompareRowProps {
  proposal: Proposal;
  validation: NonNullable<Proposal["validation"]>;
  /** 승인 뒤면 열 제목이 바꾸기 전 / 바꾼 뒤 */
  approved: boolean;
  /** 차이 줄은 열린 제안에서만 */
  open: boolean;
}

/** 6번째 줄 "결과" (S5b.design 2·6절). ref = 머리 문장(검증 뒤 focus) */
const CompareRow = forwardRef<HTMLParagraphElement, CompareRowProps>(function CompareRow(
  { proposal, validation, approved, open },
  ref,
) {
  const { current, proposed } = validation;
  const year = Number((proposal.evidence[0]?.date ?? "").slice(0, 4));
  const gap = open ? shortfall(current, proposed) : null;
  return (
    <div className="prop-row">
      <dt>{TEXT.rowResult}</dt>
      <dd>
        <p ref={ref} tabIndex={-1} className="prop-compare-head">
          {SIM_TEXT.heading(year, formatWon(capitalOf(current)))}
        </p>
        <div className="prop-compare">
          <Cell label={approved ? TEXT.colBefore : TEXT.colCurrentRule} summary={current} />
          <Cell label={approved ? TEXT.colAfter : TEXT.colChanged} summary={proposed} />
        </div>
        {gap !== null && <p className="prop-compare-gap">{TEXT.shortfall(formatWon(gap))}</p>}
      </dd>
    </div>
  );
});

export default CompareRow;
