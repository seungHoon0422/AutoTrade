/** 일별 시세 (S9a.design 4절): 최근 20거래일 일봉, 최신이 위. 봉·기간과 무관. 펼치기(숙련은 처음부터 펼침).
 * 색은 전날 대비에만. 375에선 표만 가로로 밀리고 날짜 칸은 고정.
 * panel(S10c, 1280 이상 오른쪽 패널): 제목 + 펼친 채, 날짜·종가·전날 대비·거래량 4열, 머리 고정·몸통만 패널 안 스크롤. */
import type { DayRow } from "../api";
import { formatCount, formatDate, formatNum, formatSignedPct } from "../format";
import { TEXT } from "./stockText";

interface DailyTableProps {
  decimals: number;
  days: DayRow[];
  open: boolean;
  onToggle: () => void;
  panel?: boolean;
  /** 오늘 진행 중인 봉의 날짜: 그 줄 날짜 옆 "장 중" */
  liveDay?: string | null;
  /** 패널 탭 안(S12e~g): 제목·펼치기 버튼 없이 펼친 채(탭 이름이 제목) */
  inTab?: boolean;
}

export default function DailyTable({ decimals, days, open, onToggle, panel = false, liveDay = null, inTab = false }: DailyTableProps) {
  const hasVolume = days.some((d) => d.volume !== null);
  const topYear = days[0]?.date.slice(0, 4);
  const n = (v: number) => formatNum(v, decimals);
  return (
    <section className={`stock-daily${panel ? " stock-daily--panel" : ""}${inTab ? " stock-daily--tab" : ""}`}>
      {inTab ? null : panel ? (
        <h2 className="stock-daily-title">{TEXT.dailyTitle}</h2>
      ) : (
        <button type="button" className="stock-daily-toggle" aria-expanded={open} onClick={onToggle}>
          {open ? TEXT.dailyClose : TEXT.dailyOpen}
        </button>
      )}
      {(open || panel || inTab) && (
        <div className="stock-daily-scroll">
          <table className="stock-daily-table">
            <caption className="sim-sr">{TEXT.dailyCaption}</caption>
            <thead>
              <tr>
                <th scope="col">{TEXT.dailyDate}</th>
                <th scope="col">{TEXT.close}</th>
                <th scope="col">{TEXT.dailyChange}</th>
                {!panel && <th scope="col">{TEXT.open}</th>}
                {!panel && <th scope="col">{TEXT.high}</th>}
                {!panel && <th scope="col">{TEXT.low}</th>}
                {hasVolume && <th scope="col">{TEXT.volume}</th>}
              </tr>
            </thead>
            <tbody>
              {days.map((d) => {
                let change;
                if (d.change === null || d.change_pct === null) change = <span className="stock-muted">–</span>;
                else {
                  const cls = d.change > 0 ? "sim-up" : d.change < 0 ? "sim-down" : undefined;
                  const sign = d.change > 0 ? "+" : "";
                  change = (
                    <span className={cls}>
                      {sign}
                      {n(d.change)} ({formatSignedPct(d.change_pct)})
                    </span>
                  );
                }
                return (
                  <tr key={d.date}>
                    <th scope="row">
                      {formatDate(d.date, d.date.slice(0, 4) !== topYear)}
                      {d.date === liveDay && <span className="stock-muted"> {TEXT.inProgress}</span>}
                    </th>
                    <td>{n(d.close)}</td>
                    <td>{change}</td>
                    {!panel && <td>{n(d.open)}</td>}
                    {!panel && <td>{n(d.high)}</td>}
                    {!panel && <td>{n(d.low)}</td>}
                    {hasVolume && <td>{d.volume === null ? "–" : formatCount(d.volume)}</td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
