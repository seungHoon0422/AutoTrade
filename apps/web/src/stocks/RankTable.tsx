/** 종목 메인 표 (S10b.design 1·3·4절): 정렬 탭(밑줄형, 주소 ?sort=) + 기준 시각 + 국내 종목 20행.
 * 열 = 순위, 종목, 현재가, 등락률(칸만 상승·하락 바탕), 거래대금, 거래량, 시가총액. 767px 이하는 종목·현재가·등락률 + 정렬 기준 값.
 * 줄 전체를 누르면 상세. 1280 이상은 줄에 마우스·포커스 → 미리보기(onPick). 사실 숫자만, 평가 말 없음(D93). */
import type { FocusEvent, KeyboardEvent, MouseEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { Board, BoardRow, BoardSort } from "../api";
import ErrorLine from "../components/ErrorLine";
import Tooltip from "../components/Tooltip";
import { formatAbsPct, formatCount, formatEok, formatNum, formatSignedPct } from "../format";
import { TEXT } from "./stockText";
import "../components/SubTabs.css";

export type BoardState =
  | { kind: "loading" }
  | { kind: "ready"; board: Board }
  | { kind: "error" };

const TZ: Record<string, string> = { kr: "Asia/Seoul", us: "America/New_York" };
const CLOSE: Record<string, string> = { kr: "15:30", us: "16:00" };

/** 기준 시각: 장중 "{M월 D일} {HH:MM} 기준", 마감 뒤 "{M월 D일} 마감 기준"(그 시장 시각, 국내 15:30·미국 16:00 이후) */
export function asOfLabel(asOf: string | null, market: string): string | null {
  if (!asOf) return null;
  const t = new Date(asOf);
  if (Number.isNaN(t.getTime())) return null;
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: TZ[market] ?? TZ.kr,
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(t);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  const day = `${Number(get("month"))}월 ${Number(get("day"))}일`;
  const hm = `${get("hour")}:${get("minute")}`;
  return hm >= (CLOSE[market] ?? CLOSE.kr) ? TEXT.asOfClose(day) : TEXT.asOfTime(day, hm);
}

/** 정렬 기준 열 (머리 강조, aria-sort, 375 4번째 열) */
function sortCol(sort: BoardSort): "pct" | "amount" | "volume" | "cap" {
  return sort === "gainers" || sort === "losers" ? "pct" : sort;
}

interface RankTableProps {
  sort: BoardSort;
  state: BoardState;
  /** 서버 꺼짐을 지수 줄이 이미 알렸으면 표 자리는 조용히 */
  serverDownShown: boolean;
  onRetry: () => void;
  retrying: boolean;
  /** 1280 이상: 미리보기 대상(마우스·포커스). 그 밖은 undefined */
  picked?: string | null;
  onPick?: (row: BoardRow) => void;
  onLeavePick?: () => void;
}

export default function RankTable(p: RankTableProps) {
  const board = p.state.kind === "ready" ? p.state.board : null;
  const asOf = board ? asOfLabel(board.as_of, board.market) : null;
  const sortLabel = TEXT.sorts.find((s) => s.value === p.sort)?.label ?? "";

  let body;
  if (p.state.kind === "loading") body = <div className="rank-wait" />;
  else if (p.state.kind === "error") {
    body = p.serverDownShown ? null : (
      <ErrorLine className="rank-status" message={TEXT.boardError} retryLabel={TEXT.retry} onRetry={p.onRetry} retrying={p.retrying} />
    );
  } else if (board!.state === "not_connected") body = <p className="rank-status agent-muted">{TEXT.boardNotConnected}</p>;
  else if (board!.state === "unavailable") {
    body = <ErrorLine className="rank-status" message={TEXT.boardError} retryLabel={TEXT.retry} onRetry={p.onRetry} retrying={p.retrying} />;
  } else body = <Table {...p} board={board!} caption={TEXT.boardCaption(sortLabel, asOf ?? "")} />;

  return (
    <section className="rank">
      <div className="rank-bar">
        <nav className="sub-tabs rank-tabs" aria-label={TEXT.sortGroup}>
          {TEXT.sorts.map((s) => (
            <Tooltip key={s.value} text={s.tip}>
              <Link
                to={s.value === "amount" ? "/stocks" : `/stocks?sort=${s.value}`}
                replace
                className="sub-tab"
                aria-current={s.value === p.sort ? "page" : undefined}
              >
                {s.label}
              </Link>
            </Tooltip>
          ))}
        </nav>
        {asOf && board?.state === "ok" && <p className="rank-asof">{asOf}</p>}
      </div>
      {body}
    </section>
  );
}

function Table({ board, sort, caption, picked, onPick, onLeavePick }: { board: Board; sort: BoardSort; caption: string } & RankTableProps) {
  const navigate = useNavigate();
  const col = sortCol(sort);
  const th = (key: string, label: string) => (
    <th
      scope="col"
      className={`col-${key}${key === col ? " is-sorted" : ""}`}
      aria-sort={key === col ? (sort === "losers" ? "ascending" : "descending") : undefined}
    >
      {label}
    </th>
  );
  const eok = (v: number | null) => (v === null ? "–" : formatEok(v));
  // 375: 4번째 열 = 정렬 기준 값(상승률·하락률 탭이면 거래대금)
  const mobileCol = col === "pct" ? "amount" : col;

  const open = (row: BoardRow) => navigate(`/stocks/kr/${row.code}`);
  return (
    <table className={`rank-table rank-table--m-${mobileCol}`} onMouseLeave={onLeavePick}>
      <caption className="sim-sr">{caption}</caption>
      <thead>
        <tr>
          {th("rank", TEXT.colRank)}
          {th("name", TEXT.colName)}
          {th("price", TEXT.colPrice)}
          {th("pct", TEXT.colPct)}
          {th("amount", TEXT.colAmount)}
          {th("volume", TEXT.colVolume)}
          {th("cap", TEXT.colCap)}
        </tr>
      </thead>
      <tbody>
        {board.rows.map((r) => {
          const pct = r.change_pct;
          const tone = pct === null || pct === 0 ? "" : pct > 0 ? "is-up" : "is-down";
          const pick = () => onPick?.(r);
          return (
            <tr
              key={r.code}
              className={picked === r.code ? "is-picked" : undefined}
              onClick={(e: MouseEvent) => {
                if (!(e.target as HTMLElement).closest("a")) open(r);
              }}
              onMouseEnter={pick}
              onFocus={(e: FocusEvent) => e.target instanceof HTMLAnchorElement && pick()}
              onKeyDown={(e: KeyboardEvent) => e.key === "Enter" && !(e.target instanceof HTMLAnchorElement) && open(r)}
            >
              <td className="col-rank">{r.rank}</td>
              <td className="col-name">
                <Link to={`/stocks/kr/${r.code}`} className="rank-name">
                  {r.name}
                </Link>
                <span className="rank-code">{r.code}</span>
              </td>
              <td className="col-price">{formatNum(r.price, board.decimals)}</td>
              <td className="col-pct">
                {pct === null ? (
                  "–"
                ) : (
                  <>
                    <span className={`rank-pct ${tone}`} aria-hidden="true">
                      {pct === 0 ? "0.00%" : formatSignedPct(pct)}
                    </span>
                    <span className="sim-sr">{pct === 0 ? "0.00%" : TEXT.srPct(formatAbsPct(pct), pct > 0)}</span>
                  </>
                )}
              </td>
              <td className="col-amount">{eok(r.amount)}</td>
              <td className="col-volume">{r.volume === null ? "–" : formatCount(r.volume)}</td>
              <td className="col-cap">{eok(r.market_cap)}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
