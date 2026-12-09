import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getBoard, getBoardPreview, type BoardPreview, type BoardRow, type BoardSort, type Market } from "../api";
import Page from "../components/Page";
import { COARSE, matches, useMedia, WIDE } from "../components/useMedia";
import IndexStrip from "./IndexStrip";
import MarketTabs from "./MarketTabs";
import PreviewPanel from "./PreviewPanel";
import RankTable, { type BoardState } from "./RankTable";
import StockSearch from "./StockSearch";
import { boardDelay, nextDelayFor } from "./liveMath";
import { usePoll } from "./usePoll";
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

  const stateRef = useRef(state);
  stateRef.current = state;

  // 탭을 바꾸면 밑줄은 바로, 표는 새 결과까지 앞 값 그대로.
  // 그 뒤 계속 갱신 (S12b, D120·D121): 장 열림 15초, 닫힘 다음 상태 바뀐 뒤, 키 없음 멈춤, 탭이 안 보이면 미룸. 보고 있는 시장·정렬만
  useEffect(() => {
    const mine = ++seq.current;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pending = false;
    const current = () => mine === seq.current;
    const schedule = (ms: number | null) => {
      clearTimeout(timer);
      if (ms !== null) timer = setTimeout(run, ms);
    };
    async function run() {
      if (!current()) return;
      if (document.hidden) {
        pending = true;
        return;
      }
      pending = false;
      try {
        const board = await getBoard(market, sort);
        if (!current()) return;
        setState({ kind: "ready", board });
        schedule(boardDelay(board, Date.now()));
      } catch {
        if (!current()) return;
        // 직전 값(같은 시장) 유지 + 기준 시각 멈춤, 다음 주기에 다시. 없으면 오류 문구(다시 시도)
        const s = stateRef.current;
        if (s.kind === "ready" && s.board.market === market) {
          setState({ kind: "ready", board: { ...s.board, stale: true } });
          schedule(boardDelay(s.board, Date.now()));
        } else setState({ kind: "error" });
      } finally {
        if (current()) setRetrying(false);
      }
    }
    const onVisible = () => {
      if (!document.hidden && pending) void run();
    };
    document.addEventListener("visibilitychange", onVisible);
    void run();
    return () => {
      seq.current++;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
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
  const dwell = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const show = useCallback((code: string) => setPicked(code), []);

  // 처음엔 표 1위. 시장·정렬을 바꿨을 때만 다시 정함(고른 종목이 새 표에 없으면 1위).
  // 갱신으로 순서가 바뀌거나 표에서 빠져도 고른 종목 그대로(종목 기준, S12b)
  const boardKey = board ? `${board.market}/${board.sort}` : null;
  const rowsRef = useRef<BoardRow[]>([]);
  rowsRef.current = board?.rows ?? [];
  const pickedRef = useRef(picked);
  pickedRef.current = picked;
  useEffect(() => {
    if (!wide || !boardKey) return;
    const rows = rowsRef.current;
    const cur = pickedRef.current;
    if (cur && rows.some((r) => r.code === cur)) return;
    if (rows[0]) show(rows[0].code);
  }, [wide, boardKey, show]);

  const onPick = useCallback(
    (row: BoardRow) => {
      clearTimeout(dwell.current);
      dwell.current = setTimeout(() => show(row.code), DWELL_MS);
    },
    [show],
  );
  const onLeavePick = useCallback(() => clearTimeout(dwell.current), []);
  useEffect(() => () => clearTimeout(dwell.current), []);

  // 고른 종목이 갱신으로 표에서 빠지면 마지막으로 본 행 값 그대로. 같은 시장 행만(시장을 바꾼 직후 앞 시장 코드로 미리보기를 부르지 않게)
  const lastRow = useRef<{ market: Market; row: BoardRow } | null>(null);
  const found = board?.rows.find((r) => r.code === picked) ?? null;
  if (found && board) lastRow.current = { market: board.market, row: found };
  const kept = lastRow.current;
  const row = found ?? (kept && kept.row.code === picked && kept.market === market && board?.market === market ? kept.row : null);

  // 미리보기 값 (S12c·S12d, D123): 고른 종목 하나만, 상세 머리와 같은 주기(장 열림 15초, 닫힘 다음 상태 바뀐 뒤).
  // 늦게 온 앞 응답은 버림(usePoll). 표에서 빠져 null이 오면 직전 값 유지 + 멈춤. 다시 고르면 받은 값부터 바로
  const previewKey = wide && row ? `${market}/${row.code}` : null;
  const polled = usePoll<BoardPreview | null>(
    previewKey,
    useCallback(() => getBoardPreview(market, picked ?? ""), [market, picked]),
    (p, now) => (p ? nextDelayFor(p.live.data?.session, p.live.state === "ok", now) : null),
  );
  const previews = useRef(new Map<string, BoardPreview>());
  if (previewKey && polled) previews.current.set(previewKey, polled);
  const preview = previewKey ? (polled ?? previews.current.get(previewKey) ?? null) : null;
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
      className={wide ? "page--fit" : undefined}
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
            <PreviewPanel market={market} row={row} decimals={board.decimals} type={defaultType(board.experience)} preview={preview} />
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
