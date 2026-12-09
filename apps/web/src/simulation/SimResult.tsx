import type { Run } from "../api";
import { formatAbsPct, formatSignedPct, formatSignedWon, formatWon } from "../format";
import { noteOf, TEXT } from "./simText";

/** 최종 금액 + 손익 한 줄 + 안내. 상승·하락색은 손익 줄에만 (S3a.design 2-2).
 *  안내 = v1 지금 줄, v2 비용 합계 줄 (L1e1) */
export default function SimResult({ run }: { run: Run }) {
  const { final_krw, pnl_krw, pnl_pct } = run.summary;
  return (
    <div className="sim-result" aria-live="polite" aria-atomic="true">
      <p className="agent-big">{formatWon(final_krw)}</p>
      <p className={`sim-pnl${toneOf(pnl_krw)}`}>
        <PnlText won={pnl_krw} pct={pnl_pct} />
      </p>
      <p className="sim-note">{noteOf(run)}</p>
    </div>
  );
}

/** 손익 색 클래스 (앞 공백 포함). 0은 색 없음 */
export function toneOf(won: number): string {
  return won > 0 ? " sim-up" : won < 0 ? " sim-down" : "";
}

/** "+8만 3,427 원 (+0.83%)" + 화면 읽기 문장. 결과 블록·비용 표 손익 칸이 같은 모양 (L1e.design 2절) */
export function PnlText({ won, pct }: { won: number; pct: number }) {
  // 원과 %의 부호는 원 금액 기준으로 맞춘다
  const signed = won === 0 ? 0 : Math.sign(won) * Math.abs(pct);
  const spoken =
    won > 0
      ? TEXT.srUp(formatWon(won), formatAbsPct(pct))
      : won < 0
        ? TEXT.srDown(formatWon(-won), formatAbsPct(pct))
        : TEXT.srFlat;
  return (
    <>
      <span aria-hidden="true">
        <span className="sim-nowrap">{formatSignedWon(won)}</span>{" "}
        <span className="sim-nowrap">({formatSignedPct(signed)})</span>
      </span>
      <span className="sim-sr">{spoken}</span>
    </>
  );
}
