import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ListingUnavailableError, searchStocks, type StockBasics } from "../api";
import ErrorLine from "../components/ErrorLine";
import { EXCHANGE, TEXT } from "./stockText";

/** 입력이 멈추고 이 시간 뒤에 찾는다 */
const DEBOUNCE_MS = 200;
const MAX_LEN = 40; // 서버 max_length와 같게: 422가 나올 일이 없게

type Status = "idle" | "results" | "listingError" | "serverError";

interface StockSearchProps {
  /** /stocks 첫 진입 때만 true. 종목 화면에선 h1로 focus가 간다 */
  autoFocus?: boolean;
}

/** 종목 찾기 콤보박스. 빈 검색엔 아무 목록도 없다(D46). 결과는 서버 순서 그대로. */
export default function StockSearch({ autoFocus = false }: StockSearchProps) {
  const navigate = useNavigate();
  const id = useId();
  const listId = `${id}-list`;
  const rootRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLElement | null>(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [results, setResults] = useState<StockBasics[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [retrying, setRetrying] = useState(false);
  const seq = useRef(0); // 늦게 온 앞 요청 결과는 버린다
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const enterPending = useRef(false); // 결과가 오기 전에 Enter → 오면 첫 줄을 연다
  const inflight = useRef(false);

  useEffect(() => () => clearTimeout(timer.current), []);

  /** 목록 자리(결과 ul 또는 빈·오류 div, 하나만 그려진다) */
  const setList = (el: HTMLElement | null) => {
    listRef.current = el;
  };

  // 바깥을 누르면 닫는다
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);

  function go(stock: StockBasics) {
    clearTimeout(timer.current);
    timer.current = undefined;
    seq.current++;
    inflight.current = false;
    enterPending.current = false;
    setQ("");
    setResults([]);
    setStatus("idle");
    setOpen(false);
    setActive(-1);
    navigate(`/stocks/${stock.market}/${encodeURIComponent(stock.code)}`);
  }

  async function run(text: string) {
    timer.current = undefined;
    const mine = ++seq.current;
    inflight.current = true;
    try {
      const found = await searchStocks(text);
      if (mine !== seq.current) return;
      inflight.current = false;
      if (enterPending.current && found.length > 0) {
        go(found[0]);
        return;
      }
      enterPending.current = false;
      setResults(found);
      setStatus("results");
    } catch (e) {
      if (mine !== seq.current) return;
      inflight.current = false;
      enterPending.current = false;
      setResults([]);
      setStatus(e instanceof ListingUnavailableError ? "listingError" : "serverError");
    }
    setActive(-1);
    setOpen(true);
  }

  function onChange(text: string) {
    setQ(text);
    clearTimeout(timer.current);
    enterPending.current = false;
    if (!text.trim()) {
      timer.current = undefined;
      seq.current++; // 진행 중인 요청 결과도 버린다
      inflight.current = false;
      setResults([]);
      setStatus("idle");
      setOpen(false);
      setActive(-1);
      return;
    }
    timer.current = setTimeout(() => void run(text), DEBOUNCE_MS);
  }

  async function retry() {
    setRetrying(true);
    await run(q);
    setRetrying(false);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    const listed = open && status === "results" ? results : [];
    if (e.key === "ArrowDown") {
      if (!open && status !== "idle") {
        setOpen(true);
        e.preventDefault();
        return;
      }
      if (listed.length === 0) return;
      e.preventDefault();
      setActive((i) => Math.min(i + 1, listed.length - 1));
    } else if (e.key === "ArrowUp") {
      if (listed.length === 0) return;
      e.preventDefault();
      setActive((i) => (i <= 0 ? 0 : i - 1));
    } else if (e.key === "Enter") {
      if (!q.trim()) return;
      e.preventDefault();
      if (listed.length > 0) {
        go(listed[active >= 0 ? active : 0]);
      } else if (timer.current !== undefined) {
        // 아직 결과 전: 바로 찾고, 오면 첫 줄을 연다
        clearTimeout(timer.current);
        enterPending.current = true;
        void run(q);
      } else if (inflight.current) {
        enterPending.current = true;
      }
    } else if (e.key === "Escape") {
      if (open) {
        e.preventDefault();
        setOpen(false);
      }
    }
  }

  const showList = open && status !== "idle";

  // 목록이 열리거나 바뀌면 화면 안에 보이게(홈 맨 아래 검색). 이미 보이면 움직이지 않는다(nearest)
  useEffect(() => {
    if (showList) listRef.current?.scrollIntoView({ block: "nearest" });
  }, [showList, status, results.length]);
  const activeId = showList && status === "results" && active >= 0 ? `${id}-opt-${active}` : undefined;
  const srText =
    status === "results" ? (results.length > 0 ? TEXT.found(results.length) : TEXT.noResults) : "";

  return (
    <div className="stock-search" ref={rootRef}>
      <input
        className="stock-search-input"
        type="text"
        role="combobox"
        aria-label={TEXT.searchLabel}
        aria-expanded={showList}
        aria-controls={listId}
        aria-activedescendant={activeId}
        aria-autocomplete="list"
        autoComplete="off"
        autoCorrect="off"
        autoCapitalize="off"
        spellCheck={false}
        enterKeyHint="search"
        placeholder={TEXT.placeholder}
        maxLength={MAX_LEN}
        value={q}
        autoFocus={autoFocus}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        onFocus={() => status !== "idle" && q.trim() && setOpen(true)}
      />
      <span className="sim-sr" aria-live="polite">
        {srText}
      </span>
      {showList && status === "results" && results.length > 0 && (
        <ul ref={setList} id={listId} className="stock-search-list" role="listbox" aria-label={TEXT.listLabel}>
          {results.map((s, i) => (
            <li
              key={`${s.market}-${s.code}`}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              aria-label={`${s.name} ${s.code} ${EXCHANGE[s.exchange]}`}
              className={i === active ? "stock-search-row is-active" : "stock-search-row"}
              onPointerDown={(e) => e.preventDefault()} // 입력 focus 유지
              onPointerEnter={() => setActive(i)}
              onClick={() => go(s)}
            >
              <span className="stock-search-name">{s.name}</span>
              <span className="stock-search-meta">
                <span>{s.code}</span>
                <span>{EXCHANGE[s.exchange]}</span>
                {s.name_en && <span className="stock-search-en">{s.name_en}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      {showList && !(status === "results" && results.length > 0) && (
        <div ref={setList} id={listId} className="stock-search-list">
          {status === "results" ? (
            <p className="stock-search-empty">{TEXT.noResults}</p>
          ) : (
            <ErrorLine
              className="stock-search-error"
              message={status === "listingError" ? TEXT.listingError : TEXT.serverError}
              retryLabel={TEXT.retry}
              onRetry={retry}
              retrying={retrying}
            />
          )}
        </div>
      )}
    </div>
  );
}
