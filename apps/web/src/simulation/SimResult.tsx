import type { Run } from "../api";
import { formatAbsPct, formatSignedPct, formatSignedWon, formatWon } from "../format";
import { TEXT } from "./simText";

/** 최종 금액 + 손익 한 줄 + 안내. 상승·하락색은 손익 줄에만 (S3a.design 2-2) */
export default function SimResult({ run }: { run: Run }) {
  const { final_krw, pnl_krw, pnl_pct } = run.summary;
  const tone = pnl_krw > 0 ? "sim-pnl sim-up" : pnl_krw < 0 ? "sim-pnl sim-down" : "sim-pnl";
  // 원과 %의 부호는 원 금액 기준으로 맞춘다
  const pct = pnl_krw === 0 ? 0 : Math.sign(pnl_krw) * Math.abs(pnl_pct);
  const spoken =
    pnl_krw > 0
      ? TEXT.srUp(formatWon(pnl_krw), formatAbsPct(pnl_pct))
      : pnl_krw < 0
        ? TEXT.srDown(formatWon(-pnl_krw), formatAbsPct(pnl_pct))
        : TEXT.srFlat;

  return (
    <div className="sim-result" aria-live="polite" aria-atomic="true">
      <p className="agent-big">{formatWon(final_krw)}</p>
      <p className={tone}>
        <span aria-hidden="true">
          <span className="sim-nowrap">{formatSignedWon(pnl_krw)}</span>{" "}
          <span className="sim-nowrap">({formatSignedPct(pct)})</span>
        </span>
        <span className="sim-sr">{spoken}</span>
      </p>
      <p className="sim-note">{run.market === "us" ? TEXT.noteUs : TEXT.noteKr}</p>
    </div>
  );
}
