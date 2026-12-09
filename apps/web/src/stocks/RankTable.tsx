/** 종목 메인 표 (S10b.design 1·3·4절): 정렬 탭(밑줄형, 주소 ?sort=) + 기준 시각 + 국내 종목 20행.
 * 열 = 순위, 종목, 현재가, 등락률(칸만 상승·하락 바탕), 거래대금, 거래량, 시가총액. 767px 이하는 종목·현재가·등락률 + 정렬 기준 값.
 * 줄 전체를 누르면 상세. 1280 이상은 줄에 마우스·포커스 → 미리보기(onPick). 사실 숫자만, 평가 말 없음(D93). */
import { useEffect, useRef, type FocusEvent, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { Board, BoardRow, BoardSort, Market } from "../api";
import ErrorLine from "../components/ErrorLine";
import Tooltip from "../components/Tooltip";
import { formatAbsPct } from "../format";
import { clock, type CellCol, type Changed } from "./liveMath";
import MarketState from "./MarketState";
import { boardPath } from "./MarketTabs";
import { TEXT } from "./stockText";
import { cellText, useChangedCells } from "./useChangedCells";
import "../components/SubTabs.css";

export type BoardState =
  | { kind: "loading" }
  | { kind: "ready"; board: Board }
  | { kind: "error" };

/** 기준 시각 ISO → 한국 시각 "HH:MM"(오늘) / "M월 D일 HH:MM" (S11: 화면 시각은 전부 한국 시각) */
export function asOfClock(asOf: string | null): string | null {
  return asOf ? clock(asOf, Date.now()) : null;
}

/** 정렬 기준 열 (머리 강조, aria-sort, 375 4번째 열) */
function sortCol(sort: BoardSort): "pct" | "amount" | "volume" | "cap" {
  return sort === "gainers" || sort === "losers" ? "pct" : sort;
}

interface RankTableProps {
  market: Market;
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
  const asOf = board ? asOfClock(board.as_of) : null;
  const sortLabel = TEXT.sorts.find((s) => s.value === p.sort)?.label ?? "";
  // 표 몸통만 상자 안 스크롤 (S12a). 시장·정렬 탭을 바꿀 때만 맨 위로
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (box.current) box.current.scrollTop = 0;
  }, [p.market, p.sort]);
  // 값이 바뀐 칸만 잠깐 테두리 (S12b). 갱신 때 표는 새 배열, 줄 key = 코드라 스크롤·올려 둔 줄은 그대로
  const changed = useChangedCells(board);

  let body;
  if (p.state.kind === "loading") body = <div className="rank-wait" />;
  else if (p.state.kind === "error") {
    body = p.serverDownShown ? null : (
      <ErrorLine className="rank-status" message={TEXT.boardError} retryLabel={TEXT.retry} onRetry={p.onRetry} retrying={p.retrying} />
    );
  } else if (board!.state === "not_connected") {
    body = <p className="rank-status agent-muted">{p.market === "us" ? TEXT.usNotConnected : TEXT.boardNotConnected}</p>;
  }
  else if (board!.state === "unavailable") {
    body = <ErrorLine className="rank-status" message={TEXT.boardError} retryLabel={TEXT.retry} onRetry={p.onRetry} retrying={p.retrying} />;
  } else {
    const at = asOf ? TEXT.asOf(asOf) : "";
    body = <Table {...p} board={board!} changed={changed} caption={p.market === "us" ? TEXT.boardCaptionUs(sortLabel, at) : TEXT.boardCaption(sortLabel, at)} />;
  }

  return (
    <section className="rank">
      <div className="rank-bar">
        <nav className="sub-tabs rank-tabs" aria-label={TEXT.sortGroup}>
          {TEXT.sorts.map((s) => (
            <Tooltip key={s.value} text={s.tip}>
              <Link
                to={boardPath(p.market, s.value)}
                replace
                className="sub-tab"
                aria-current={s.value === p.sort ? "page" : undefined}
              >
                {s.label}
              </Link>
            </Tooltip>
          ))}
        </nav>
        {board?.state === "ok" && (board.session || board.as_of) && (
          <p className="rank-asof">
            <MarketState session={board.session} at={board.as_of} stale={board.stale} />
          </p>
        )}
      </div>
      <div className="rank-box" ref={box}>
        {body}
      </div>
    </section>
  );
}

function Table({ board, sort, caption, picked, onPick, onLeavePick, changed }: { board: Board; sort: BoardSort; caption: string; changed: Changed } & RankTableProps) {
  const navigate = useNavigate();
  const col = sortCol(sort);
  const th = (key: string, label: ReactNode) => (
    <th
      scope="col"
      className={`col-${key}${key === col ? " is-sorted" : ""}`}
      aria-sort={key === col ? (sort === "losers" ? "ascending" : "descending") : undefined}
    >
      {label}
    </th>
  );
  // 375: 4번째 열 = 정렬 기준 값(상승률·하락률 탭이면 거래대금)
  const mobileCol = col === "pct" ? "amount" : col;

  const market = board.market;
  const href = (row: BoardRow) => `/stocks/${market}/${encodeURIComponent(row.code)}`;
  const open = (row: BoardRow) => navigate(href(row));
  // 미국 탭: 금액 열 머리에 (달러). 거래대금이 원화 환산이면 그 열은 국내와 같은 이름(S11f)
  const usd = board.currency === "USD";
  const amountUsd = board.amount_currency === "USD";
  // 375: 열 머리 두 줄 허용(거래대금 / (달러)) — 괄호 앞에서만 줄바꿈 (S11.design 5절)
  const dollar = (label: string) => {
    const s = TEXT.dollar(label);
    const i = s.indexOf("(");
    return i > 0 ? <>{s.slice(0, i)}<wbr />{s.slice(i)}</> : s;
  };
  return (
    <table className={`rank-table rank-table--m-${mobileCol}`} onMouseLeave={onLeavePick}>
      <caption className="sim-sr">{caption}</caption>
      <thead>
        <tr>
          {th("rank", TEXT.colRank)}
          {th("name", TEXT.colName)}
          {th("price", usd ? dollar(TEXT.colPrice) : TEXT.colPrice)}
          {th("pct", TEXT.colPct)}
          {th("amount", amountUsd ? dollar(TEXT.colAmount) : TEXT.colAmount)}
          {th("volume", TEXT.colVolume)}
          {th("cap", usd ? dollar(TEXT.colCap) : TEXT.colCap)}
        </tr>
      </thead>
      <tbody>
        {board.rows.map((r) => {
          const pct = r.change_pct;
          const tone = pct === null || pct === 0 ? "" : pct > 0 ? "is-up" : "is-down";
          const pick = () => onPick?.(r);
          const text = cellText(r, board.decimals);
          const flash = changed.get(r.code);
          const fx = (col: CellCol) => (flash?.[col] ? ` is-flash-${flash[col]}` : "");
          const val = (col: CellCol) => <span className={`rank-val${fx(col)}`}>{text[col]}</span>;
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
                <Link to={href(r)} className="rank-name">
                  {r.name}
                </Link>
                <span className="rank-code">{r.code}</span>
              </td>
              <td className="col-price">{val("price")}</td>
              <td className="col-pct">
                {pct === null ? (
                  "–"
                ) : (
                  <>
                    <span className={`rank-pct ${tone}${fx("pct")}`} aria-hidden="true">
                      {text.pct}
                    </span>
                    <span className="sim-sr">{pct === 0 ? "0.00%" : TEXT.srPct(formatAbsPct(pct), pct > 0)}</span>
                  </>
                )}
              </td>
              <td className="col-amount">{val("amount")}</td>
              <td className="col-volume">{val("volume")}</td>
              <td className="col-cap">{val("cap")}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
