import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getBoard, getBoardPreview, type BoardRow, type BoardSort, type Candle, type Market } from "../api";
import Page from "../components/Page";
import { COARSE, matches, useMedia, WIDE } from "../components/useMedia";
import IndexStrip from "./IndexStrip";
import MarketTabs from "./MarketTabs";
import PreviewChart from "./PreviewChart";
import RankTable, { type BoardState } from "./RankTable";
import StockSearch from "./StockSearch";
import { TEXT } from "./stockText";
import { defaultType } from "./toggles";
import "../agent/agent.css"; // .agent-muted
import "../simulation/simulation.css"; // .sim-sr, .sim-up, .sim-down
import "./stocks.css";

const SORTS: BoardSort[] = ["amount", "volume", "gainers", "losers", "cap"];
const DWELL_MS = 200; // 이만큼 머문 줄만 미리보기를 부른다 (D101)

function isSort(v: string | null): v is BoardSort {
  return SORTS.includes(v as BoardSort);
}

/** /stocks[?market=us][&sort=] (S10b·S11f): h1 + 검색 → 지수 줄 → 국내/미국 → 종목 표(+ 1280 이상 미리보기).
 * 검색 순서는 D69 그대로(표 값이 안 섞임). 마지막 탭(국내, 미국)은 주소에 남는다. */
export default function StocksPage() {
  const [params] = useSearchParams();
  const raw = params.get("sort");
  const sort: BoardSort = isSort(raw) ? raw : "amount";
  const market: Market = params.get("market") === "us" ? "us" : "kr";
  const wide = useMedia(WIDE);

  const [state, setState] = useState<BoardState>({ kind: "loading" });
  const [retrying, setRetrying] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [serverDown, setServerDown] = useState(false);
  const seq = useRef(0);

  // 탭을 바꾸면 밑줄은 바로, 표는 새 결과까지 앞 값 그대로
  useEffect(() => {
    const mine = ++seq.current;
    getBoard(market, sort)
      .then((board) => mine === seq.current && setState({ kind: "ready", board }))
      .catch(() => mine === seq.current && setState((s) => (s.kind === "ready" && s.board.market === market ? s : { kind: "error" })))
      .finally(() => mine === seq.current && setRetrying(false));
  }, [market, sort, attempt]);

  const retry = useCallback(() => {
    setRetrying(true);
    setAttempt((n) => n + 1);
  }, []);

  // ---- 미리보기 (1280 이상) ----
  // 시장을 바꾸면 앞 시장 표는 안 보임(정렬 탭만 바꿀 때는 앞 값 그대로)
  const shown: BoardState = state.kind === "ready" && state.board.market !== market ? { kind: "loading" } : state;
  const board = shown.kind === "ready" && shown.board.state === "ok" ? shown.board : null;
  const [picked, setPicked] = useState<string | null>(null);
  const [bars, setBars] = useState<Candle[] | null>(null);
  const cache = useRef(new Map<string, Candle[] | null>());
  const dwell = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const want = useRef<string | null>(null);

  const show = useCallback((code: string) => {
    want.current = code;
    setPicked(code);
    const key = `${market}/${code}`;
    const hit = cache.current.get(key);
    if (hit !== undefined) {
      setBars(hit);
      return;
    }
    getBoardPreview(market, code)
      .then((p) => {
        const b: Candle[] | null = p ? p.bars.map(([d, o, h, l, c]) => [d, o, h, l, c, null]) : null;
        cache.current.set(key, b);
        if (want.current === code) setBars(b); // 늦게 온 앞 응답은 버린다
      })
      .catch(() => want.current === code && setBars(null)); // 5초 넘음·실패 → 차트 자리만 빔
  }, [market]);

  // 처음엔 표 1위. 표가 바뀌어도 고른 종목이 표에 있으면 그대로
  const first = board?.rows[0]?.code ?? null;
  useEffect(() => {
    if (!wide || !board || !first) return;
    if (picked && board.rows.some((r) => r.code === picked)) return;
    show(first);
  }, [wide, board, first, picked, show]);

  const onPick = useCallback(
    (row: BoardRow) => {
      clearTimeout(dwell.current);
      dwell.current = setTimeout(() => show(row.code), DWELL_MS);
    },
    [show],
  );
  const onLeavePick = useCallback(() => clearTimeout(dwell.current), []);
  useEffect(() => () => clearTimeout(dwell.current), []);

  const row = board?.rows.find((r) => r.code === picked) ?? null;
  const table = (
    <RankTable
      market={market}
      sort={sort}
      state={shown}
      serverDownShown={serverDown}
      onRetry={retry}
      retrying={retrying}
      picked={wide ? picked : undefined}
      onPick={wide ? onPick : undefined}
      onLeavePick={wide ? onLeavePick : undefined}
    />
  );
  return (
    <Page
      title={TEXT.title}
      renderHeading={(h1) => (
        <div className="stocks-head">
          {h1}
          <div className="stocks-head-search">
            <StockSearch autoFocus={!matches(COARSE)} />
          </div>
        </div>
      )}
    >
      <IndexStrip onServerError={setServerDown} onRetry={retry} />
      <MarketTabs market={market} sort={sort} />
      {wide ? (
        <div className="stocks-board">
          {table}
          {board ? (
            <PreviewChart market={market} row={row} decimals={board.decimals} type={defaultType(board.experience)} bars={row ? bars : null} />
          ) : (
            <aside className="preview" aria-label={TEXT.previewLabel} />
          )}
        </div>
      ) : (
        table
      )}
    </Page>
  );
}
