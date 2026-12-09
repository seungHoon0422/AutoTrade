import { useId, useState } from "react";
import { Link } from "react-router-dom";
import type { Run } from "../api";
import Button from "../components/Button";
import { formatDate, formatNum, formatSignedWon, formatWon } from "../format";
import { PROPOSALS_PATH } from "../proposals/proposalText";
import { PnlText, toneOf } from "./SimResult";
import { buyRuleOf, costItemsOf, excludedLineOf, fxRuleOf, grossPnlOf, symbolLineOf, TEXT } from "./simText";

/** 자세히 보기 펼치기 + 제안 링크(S5a 기다림, S5c 자동으로 바뀜. 있을 때만).
 * 숙련은 펼친 채, 입문·중급은 접힌 채 시작. 상태 저장 없음 (S3a.design 2-3).
 * v1 실행은 지금 그대로(종목, 규칙 두 줄, 잠금 줄). v2는 비용 표·조건 표가 더 있다 (L1e.design 2절) */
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
  const v2 = run.engine_version >= 2;
  const toggle = v2 ? (open ? TEXT.detailsHideV2 : TEXT.detailsShowV2) : open ? TEXT.detailsHide : TEXT.detailsShow;

  return (
    <div className="sim-details">
      <div className="sim-details-bar">
        <Button variant="text" aria-expanded={open} aria-controls={panelId} onClick={() => setOpen((v) => !v)}>
          {toggle}
        </Button>
        {proposalLink && (
          <Link to={PROPOSALS_PATH} className="btn btn--text btn--blue">
            {proposalLink}
          </Link>
        )}
      </div>
      <div id={panelId} className="sim-details-panel" hidden={!open}>
        {v2 && <CostTable run={run} />}
        <p className={v2 ? "sim-note sim-gap" : "sim-note"}>
          {TEXT.symbolsLine(formatDate(period.start, true), symbols.length)}
        </p>
        <table className="basis-table agent-table--locked">
          <tbody>
            {symbols.map((s) => (
              <tr key={s.code}>
                <th scope="row">{s.name || s.code}</th>
                <td>{symbolLineOf(run, s, (day) => formatDate(day))}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="sim-rule">{buyRuleOf(run, (day) => formatDate(day))}</p>
        <p className="sim-rule sim-rule--next">
          {v2 ? TEXT.ruleStopV2(strategy.stop_loss_pct) : TEXT.ruleStop(strategy.stop_loss_pct)}
        </p>
        {v2 ? (
          <Conditions run={run} />
        ) : (
          <p className="sim-note sim-locked">{TEXT.locked}</p>
        )}
      </div>
    </div>
  );
}

/** 비용 전 손익 → 거래 비용(항목) → 비용 뺀 손익 + 기간 끝 안내. 값은 저장된 summary 그대로 (L1e.design 2절).
 *  합계가 없는 v2 실행(있으면 안 됨)은 표를 그리지 않는다 ("0 원" 금지) */
function CostTable({ run }: { run: Run }) {
  const { gross_final_krw, costs_krw, pnl_krw, pnl_pct } = run.summary;
  if (gross_final_krw === undefined || !costs_krw) return null;
  const gross = grossPnlOf(gross_final_krw, run.capital_krw);
  return (
    <>
      <table className="basis-table sim-cost-table">
        <tbody>
          <tr>
            <th scope="row">{TEXT.grossPnl}</th>
            <td className={toneOf(gross.won).trim() || undefined}>
              <PnlText won={gross.won} pct={gross.pct} />
            </td>
          </tr>
          <tr>
            <th scope="row">{TEXT.costs}</th>
            <td>{formatSignedWon(-costs_krw.total)}</td>
          </tr>
          {costItemsOf(run.market, costs_krw).map((item) => (
            <tr key={item.label} className="sim-cost-item">
              <th scope="row">{item.label}</th>
              <td>{formatWon(item.won)}</td>
            </tr>
          ))}
          <tr>
            <th scope="row">{TEXT.netPnl}</th>
            <td className={toneOf(pnl_krw).trim() || undefined}>
              <PnlText won={pnl_krw} pct={pnl_pct} />
            </td>
          </tr>
        </tbody>
      </table>
      <p className="sim-note">{TEXT.endCosts}</p>
    </>
  );
}

/** 조건 표(기간, 미국만 시작·끝 환율) + 안내 줄(환율 기준, 넣지 않은 것, 잠금). 그 실행 당시 저장값 */
function Conditions({ run }: { run: Run }) {
  const fx = run.market === "us" ? run.fx : null; // 국내엔 환율 말이 하나도 없다
  const rate = ([day, value]: [string, number]) => TEXT.fxValue(formatNum(value, 2), formatDate(day));
  const excluded = excludedLineOf(run.costs_excluded);
  return (
    <>
      <table className="basis-table sim-cond-table">
        <tbody>
          <tr>
            <th scope="row">{TEXT.period}</th>
            <td>{TEXT.periodValue(formatDate(run.period.start), formatDate(run.evaluated_on))}</td>
          </tr>
          {fx && (
            <>
              <tr>
                <th scope="row">{TEXT.fxFirst}</th>
                <td>{rate(fx.first)}</td>
              </tr>
              <tr>
                <th scope="row">{TEXT.fxLast}</th>
                <td>{rate(fx.last)}</td>
              </tr>
            </>
          )}
        </tbody>
      </table>
      <div className="sim-cond-notes">
        {fx && <p className="sim-note">{fxRuleOf(fx)}</p>}
        {excluded && <p className="sim-note">{excluded}</p>}
        <p className="sim-note">{TEXT.locked}</p>
      </div>
    </>
  );
}
