import { useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  getStock,
  ListingUnavailableError,
  PricesUnavailableError,
  StockPricesError,
  type ChartRange,
  type Market,
  type Stock,
  type StockBasics,
} from "../api";
import ErrorLine from "../components/ErrorLine";
import Page, { usePageTitle } from "../components/Page";
import { formatAbsPct, formatDate, formatPrice, formatSignedPct, formatSignedPrice } from "../format";
import RelationLine from "./RelationLine";
import StockChart from "./StockChart";
import StockSearch from "./StockSearch";
import { DEFAULT_RANGE, EXCHANGE, RANGES, TEXT } from "./stockText";
import "../agent/agent.css"; // .agent-big, .agent-muted
import "../simulation/simulation.css"; // .sim-up, .sim-down, .sim-sr, .sim-nowrap
import "./stocks.css";

/** 이 시간 전에는 숫자 자리를 비워 둔다(깜빡임 방지). 15초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type State =
  | { key: string; kind: "ready"; stock: Stock }
  | { key: string; kind: "pricesError"; basics: StockBasics | null }
  | { key: string; kind: "notFound" }
  | { key: string; kind: "listingError" }
  | { key: string; kind: "serverError" };

function isRange(value: string | null): value is ChartRange {
  return RANGES.some((r) => r.value === value);
}

function isMarket(value: string): value is Market {
  return value === "kr" || value === "us";
}

/** /stocks/:market/:code[?range=]. 화면 하나 = 읽기 API 하나 (D19·D70). 기간을 바꾸면 같은 API를 다시 부른다. */
export default function StockPage() {
  const { market: rawMarket = "", code: rawCode = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const rangeParam = params.get("range");
  const range: ChartRange = isRange(rangeParam) ? rangeParam : DEFAULT_RANGE; // 이상한 값 → 1년
  const market = isMarket(rawMarket) ? rawMarket : null;
  const code = rawCode.toUpperCase();
  const stockKey = `${rawMarket}/${code}`;

  const [state, setState] = useState<State | null>(null);
  const [chartError, setChartError] = useState<"server" | "prices" | null>(null);
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const seq = useRef(0);
  const stateRef = useRef(state);
  stateRef.current = state;

  // 코드는 대문자로: 주소도 바꾼다 (/stocks/us/brk-b → /stocks/us/BRK-B)
  useEffect(() => {
    if (rawCode !== code) {
      navigate({ pathname: `/stocks/${rawMarket}/${encodeURIComponent(code)}`, search: location.search }, {
        replace: true,
      });
    }
  }, [rawCode, code, rawMarket, location.search, navigate]);

  useEffect(() => {
    if (!market || rawCode !== code) return;
    const mine = ++seq.current;
    const prev = stateRef.current;
    // 같은 종목이 이미 떠 있으면 기간만 바꾸는 중: 머리·차트는 새 응답이 올 때까지 앞 값 그대로
    const rangeOnly = prev?.key === stockKey && prev.kind === "ready";
    let timer: ReturnType<typeof setTimeout> | undefined;
    if (prev?.key !== stockKey) {
      setShowLoading(false);
      setChartError(null);
      timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    }
    getStock(market, code, range)
      .then((stock) => {
        if (mine !== seq.current) return; // 늦게 온 앞 응답은 버린다
        setChartError(null);
        setState(stock ? { key: stockKey, kind: "ready", stock } : { key: stockKey, kind: "notFound" });
      })
      .catch((e: unknown) => {
        if (mine !== seq.current) return;
        if (rangeOnly) {
          setChartError(e instanceof PricesUnavailableError ? "prices" : "server");
          return;
        }
        if (e instanceof StockPricesError) setState({ key: stockKey, kind: "pricesError", basics: e.stock });
        else if (e instanceof ListingUnavailableError) setState({ key: stockKey, kind: "listingError" });
        else setState({ key: stockKey, kind: "serverError" });
      })
      .finally(() => {
        if (mine === seq.current) setRetrying(false);
      });
    return () => clearTimeout(timer);
  }, [market, code, rawCode, range, stockKey, attempt]);

  function retry() {
    setRetrying(true);
    setAttempt((n) => n + 1);
  }

  function pickRange(next: ChartRange) {
    if (next === range) return;
    const p = new URLSearchParams(params);
    p.set("range", next);
    setParams(p, { replace: true });
  }

  const lead = (
    <div className="stocks-col stock-lead">
      <StockSearch />
    </div>
  );

  // 종목을 모를 때(없는 시장, 형식 틀림, 목록에 없음)
  if (!market) return <NoHead lead={lead}>{<p className="stock-status agent-muted">{TEXT.notFound}</p>}</NoHead>;

  const current = state?.key === stockKey ? state : null;

  if (current === null) {
    return (
      <NoHead lead={lead}>
        {showLoading && <p className="stock-status agent-muted">{TEXT.loading}</p>}
      </NoHead>
    );
  }
  if (current.kind === "notFound") {
    return <NoHead lead={lead}>{<p className="stock-status agent-muted">{TEXT.notFound}</p>}</NoHead>;
  }
  if (current.kind === "listingError" || current.kind === "serverError" || (current.kind === "pricesError" && !current.basics)) {
    const message =
      current.kind === "listingError" ? TEXT.listingError : current.kind === "serverError" ? TEXT.serverError : TEXT.pricesError;
    return (
      <NoHead lead={lead}>
        <ErrorLine className="stock-status" message={message} retryLabel={TEXT.retry} onRetry={retry} retrying={retrying} />
      </NoHead>
    );
  }

  const ready = current.kind === "ready" ? current.stock : null;
  const basics: StockBasics | null = ready ?? (current.kind === "pricesError" ? current.basics : null);
  if (!basics) return null;
  return (
    <Page title={basics.name} focusKey={stockKey} lead={lead}>
      <div className="stocks-col">
        <p className="stock-code-line">
          <span>{basics.code}</span>
          <span>{EXCHANGE[basics.exchange]}</span>
        </p>
        {!ready ? (
          <ErrorLine
            className="stock-head-gap"
            message={TEXT.pricesError}
            retryLabel={TEXT.retry}
            onRetry={retry}
            retrying={retrying}
          />
        ) : (
          <>
            <StockHead stock={ready} />
            <StockChart
              market={ready.market}
              chart={ready.chart}
              range={range}
              onRange={pickRange}
              error={chartError}
              onRetry={retry}
              retrying={retrying}
            />
            {ready.relation && <RelationLine relation={ready.relation} />}
          </>
        )}
      </div>
    </Page>
  );
}

/** h1 없는 상태(불러오는 중, 없는 종목, 오류). 탭 제목은 "종목 - autoTrade" */
function NoHead({ lead, children }: { lead: ReactNode; children?: ReactNode }) {
  usePageTitle(TEXT.title);
  return (
    <div className="page">
      {lead}
      <div className="stocks-col">{children}</div>
    </div>
  );
}

/** 큰 가격 → 직전 봉보다 → 날짜 */
function StockHead({ stock }: { stock: Stock }) {
  const { market, last, prev, change, change_pct: pct } = stock;
  let changeLine = null;
  if (prev && change !== null && pct !== null) {
    const day = formatDate(prev.date);
    if (change === 0) {
      changeLine = <p className="stock-change agent-muted">{TEXT.same(day)}</p>;
    } else {
      const up = change > 0;
      changeLine = (
        <p className="stock-change">
          <span className="stock-change-visible" aria-hidden="true">
            <span className="sim-nowrap stock-muted">{TEXT.than(day)}</span>
            <span className={`sim-nowrap stock-num ${up ? "sim-up" : "sim-down"}`}>
              {formatSignedPrice(change, market)} ({formatSignedPct(pct)})
            </span>
          </span>
          <span className="sim-sr">{TEXT.srChange(day, formatPrice(Math.abs(change), market), formatAbsPct(pct), up)}</span>
        </p>
      );
    }
  }
  return (
    <>
      <p className="agent-big stock-price">{formatPrice(last.close, market)}</p>
      {changeLine}
      <p className="stock-date">{TEXT.closeOn(formatDate(last.date, true))}</p>
    </>
  );
}
