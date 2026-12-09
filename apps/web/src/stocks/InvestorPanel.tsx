/** 투자자별 매매 (S11.design 6절, S11g): 제목 → 최신 하루 막대 블록(개인·외국인·기관 + 외국인 보유율) → 최근 20일 표.
 * 상승·하락색 안 씀: 숫자 ink-900 + 부호, 막대 --ink-500 한 색(방향이 부호). 합계·평균·요약 문장 없음.
 * 입문·중급: 막대 블록 + "더 보기"(표 펼침), 숙련: 처음부터 펼침. 미국 = 안 줘요, 키 없음·실패 = 문구, 0건 = 제목째 없음. */
import { useState, type ReactNode } from "react";
import type { Experience, InvestorRow, Panel } from "../api";
import Tooltip from "../components/Tooltip";
import { MOBILE, useMedia } from "../components/useMedia";
import { formatDate, formatNum } from "../format";
import { TEXT } from "./stockText";

/** 순매수 주: 부호 + 천 단위. 절댓값이 기준 이상이면 만 단위("−1,023만", 375는 100만부터 소수 1자리 "−130.7만") */
export function formatShares(v: number, mobile: boolean): { text: string; full: string | null } {
  const sign = v > 0 ? "+" : v < 0 ? "−" : "";
  const abs = Math.abs(v);
  const full = `${sign}${formatNum(abs, 0)}`;
  if (mobile && abs >= 1_000_000) return { text: `${sign}${formatNum(Math.round(abs / 1000) / 10, 1)}만`, full };
  if (!mobile && abs >= 10_000_000) return { text: `${sign}${formatNum(Math.round(abs / 10_000), 0)}만`, full };
  return { text: full, full: null };
}

function Num({ v, mobile }: { v: number | null; mobile: boolean }) {
  if (v === null) return <>-</>;
  const f = formatShares(v, mobile);
  if (!f.full) return <>{f.text}</>;
  return (
    <Tooltip text={f.full}>
      <span tabIndex={0}>{f.text}</span>
    </Tooltip>
  );
}

function rate(v: number | null): string {
  return v === null ? "-" : `${formatNum(v, 2)}%`;
}

function DateCell({ row, year }: { row: InvestorRow; year: string }) {
  return (
    <>
      {formatDate(row.date, row.date.slice(0, 4) !== year)}
      {row.provisional && <span className="inv-prov"> {TEXT.provisional}</span>}
    </>
  );
}

/** 최신 하루 막대: 길이 = 값 ÷ 그날 셋 중 가장 큰 절댓값 × 반폭. null은 막대 없음 */
function Bars({ row, year, mobile }: { row: InvestorRow; year: string; mobile: boolean }) {
  const vals: [string, number | null][] = [
    [TEXT.invIndividual, row.individual],
    [TEXT.invForeign, row.foreign],
    [TEXT.invInstitution, row.institution],
  ];
  const max = Math.max(...vals.map(([, v]) => (v === null ? 0 : Math.abs(v))));
  return (
    <div className="inv-bars" aria-hidden="true">
      <p className="inv-bars-day">
        <DateCell row={row} year={year} />
      </p>
      {vals.map(([label, v]) => {
        const ratio = v === null || max === 0 ? 0 : Math.abs(v) / max;
        return (
          <div key={label} className="inv-bar-row">
            <span className="inv-bar-label">{label}</span>
            <span className="inv-bar-value">
              <Num v={v} mobile={mobile} />
            </span>
            <span className="inv-bar-track">
              {v !== null && v !== 0 && (
                <span
                  className={v > 0 ? "inv-bar inv-bar--pos" : "inv-bar inv-bar--neg"}
                  style={{ width: `calc(${ratio} * 50%)` }}
                />
              )}
            </span>
          </div>
        );
      })}
      {row.foreign_rate !== null && (
        <p className="inv-rate">
          <span className="stock-muted">{TEXT.invRate}</span>
          <span className="inv-rate-value">{rate(row.foreign_rate)}</span>
        </p>
      )}
    </div>
  );
}

interface InvestorPanelProps {
  panel: Panel<{ rows: InvestorRow[] }> | null;
  experience: Experience;
  /** 동향 탭 첫 칩(S12f): 제목 줄 없음(칩이 대신) */
  bare?: boolean;
}

export default function InvestorPanel({ panel, experience, bare = false }: InvestorPanelProps) {
  const mobile = useMedia(MOBILE);
  const [open, setOpen] = useState(experience === "expert");
  const title = bare ? null : <h2 className="stock-daily-title">{TEXT.invTitle}</h2>;
  if (!panel) return <section className="inv">{title}</section>; // 불러오는 중: 제목만
  if (panel.state === "unsupported") return <Shell title={title} text={TEXT.unsupported} />;
  if (panel.state === "not_connected") return <Shell title={title} text={TEXT.invNotConnected} />;
  const rows = panel.data?.rows ?? null;
  if (!rows) return <Shell title={title} text={TEXT.invFailed} />;
  if (rows.length === 0) return null;
  const year = String(new Date().getFullYear());
  return (
    <section className="inv">
      {title}
      <Bars row={rows[0]} year={year} mobile={mobile} />
      {open && (
        <div className="inv-scroll">
          <table className="inv-table">
            <caption className="sim-sr">{TEXT.invCaption}</caption>
            <thead>
              <tr>
                <th scope="col">{TEXT.invDate}</th>
                <th scope="col">{TEXT.invIndividual}</th>
                <th scope="col">{TEXT.invForeign}</th>
                <th scope="col">{TEXT.invInstitution}</th>
                <th scope="col">{TEXT.invRateShort}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.date}>
                  <th scope="row">
                    <DateCell row={r} year={year} />
                  </th>
                  <td>
                    <Num v={r.individual} mobile={mobile} />
                  </td>
                  <td>
                    <Num v={r.foreign} mobile={mobile} />
                  </td>
                  <td>
                    <Num v={r.institution} mobile={mobile} />
                  </td>
                  <td>{rate(r.foreign_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {experience !== "expert" && (
        <button type="button" className="inv-more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? TEXT.less : TEXT.more}
        </button>
      )}
    </section>
  );
}

function Shell({ title, text }: { title: ReactNode; text: string }) {
  return (
    <section className="inv">
      {title}
      <p className="inv-status">{text}</p>
    </section>
  );
}
