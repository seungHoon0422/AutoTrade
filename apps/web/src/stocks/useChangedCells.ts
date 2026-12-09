/** 종목 표 바뀐 칸 표시 (S12b.design): 같은 (시장, 정렬)의 직전 응답과 종목 코드 기준으로 화면 글자를 비교해
 * 바뀐 칸만 --flash-ms 동안 얇은 테두리, --flash-fade 동안 사라짐(CSS). 처음·탭 바꾼 직후 첫 응답은 표시 없음. */
import { useEffect, useRef, useState } from "react";
import type { Board, BoardRow } from "../api";
import { formatCount, formatEok, formatNum, formatSignedPct } from "../format";
import { changedCells, type CellCol, type Changed } from "./liveMath";

const NONE: Changed = new Map();
const DASH = "–";

/** 표 칸에 보이는 글자 (RankTable이 그리는 글자와 같은 함수) */
export function cellText(row: BoardRow, decimals: number): Record<CellCol, string> {
  const pct = row.change_pct;
  return {
    price: formatNum(row.price, decimals),
    pct: pct === null ? DASH : pct === 0 ? "0.00%" : formatSignedPct(pct),
    amount: row.amount === null ? DASH : formatEok(row.amount),
    volume: row.volume === null ? DASH : formatCount(row.volume),
    cap: row.market_cap === null ? DASH : formatEok(row.market_cap),
  };
}

/** 토큰(--flash-ms + --flash-fade) 값(ms). 읽지 못하면 1300 */
function flashTotalMs(): number {
  const css = getComputedStyle(document.documentElement);
  const ms = (name: string) => parseFloat(css.getPropertyValue(name)) || 0;
  return ms("--flash-ms") + ms("--flash-fade") || 1300;
}

export function useChangedCells(board: Board | null): Changed {
  const prev = useRef<{ key: string; rows: BoardRow[] } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const [changed, setChanged] = useState<Changed>(NONE);

  useEffect(() => () => clearTimeout(timer.current), []);

  useEffect(() => {
    if (!board || board.state !== "ok") return;
    const key = `${board.market}/${board.sort}`;
    const before = prev.current && prev.current.key === key ? prev.current.rows : null;
    if (before === board.rows) return;
    prev.current = { key, rows: board.rows };
    clearTimeout(timer.current);
    const next = changedCells(before, board.rows, (r) => cellText(r, board.decimals));
    setChanged(next.size > 0 ? next : NONE);
    if (next.size > 0) timer.current = setTimeout(() => setChanged(NONE), flashTotalMs());
  }, [board]);

  return changed;
}
