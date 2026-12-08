import { useCallback, useEffect, useMemo, type ReactNode } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import {
  getStock,
  getStockInfo,
  getStockInvestors,
  getStockLive,
  ListingUnavailableError,
  StockPricesError,
  type Live,
  type Market,
  type Panel,
  type Stock,
  type StockBasics,
  type StockInfo,
} from "../api";
import { formatCap, formatEok, formatNum } from "../format";
import Badges from "./Badge";
import InfoLine, { infoItems } from "./InfoLine";
import InvestorPanel from "./InvestorPanel";
import { liveOf, mergeLive, nextDelay } from "./liveMath";
import MarketState from "./MarketState";
import { useMinuteRefresh, usePoll } from "./usePoll";
import ErrorLine from "../components/ErrorLine";
import Page, { usePageTitle } from "../components/Page";
import { useMedia, WIDE } from "../components/useMedia";
import { stockMoney } from "./money";
import QuoteBody from "./QuoteBody";
import RelationLine from "./RelationLine";
import StockHead from "./StockHead";
import StockSearch from "./StockSearch";
import { EXCHANGE, TEXT } from "./stockText";
import { useQuoteScreen, type Failure, type QuoteScreen } from "./useQuoteScreen";
import "../agent/agent.css"; // .agent-big, .agent-muted
import "../simulation/simulation.css"; // .sim-up, .sim-down, .sim-sr, .sim-nowrap
import "./stocks.css";

const INFO_MS = 5 * 60_000; // 지정 사항 5분, 나머지는 서버가 하루 캐시
const INVESTORS_MS = 3600_000;

function isMarket(value: string): value is Market {
  return value === "kr" || value === "us";
}

function stockFailure(e: unknown): Failure<StockBasics> {
  if (e instanceof StockPricesError) return { kind: "pricesError", basics: e.stock };
  if (e instanceof ListingUnavailableError) return { kind: "listingError" };
  return { kind: "serverError" };
}

/** /stocks/:market/:code[?range=&interval=&type=]. 화면 하나 = 읽기 API 하나 (D19·D70).
 * 기간·봉을 바꾸면 같은 API를 다시 부른다. 차트 모양은 주소에만, 지표 켜기는 화면 상태(새로고침하면 경험 기본값). */
export default function StockPage() {
  const { market: rawMarket = "", code: rawCode = "" } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const market = isMarket(rawMarket) ? rawMarket : null;
  const code = rawCode.toUpperCase();
  const stockKey = `${rawMarket}/${code}`;
  const wide = useMedia(WIDE); // 1280 이상: 머리 한 줄 + [차트 | 패널] (S10c)

  const enabled = market !== null && rawCode === code;
  const q = useQuoteScreen<Stock, StockBasics>({
    key: stockKey,
    enabled,
    load: (range, interval) => getStock(market as Market, code, range, interval),
    fail: stockFailure,
  });

  // 지금 값(S11a) 15초(장 열림) / 다음 상태 바뀔 때(닫힘), 종목 정보(S11b) 5분, 투자자별 매매(S11g) 1시간
  const pollKey = enabled ? stockKey : null;
  const live = usePoll<Panel<Live> | null>(
    pollKey,
    useCallback(() => getStockLive(market as Market, code), [market, code]),
    nextDelay,
  );
  const info = usePoll<Panel<StockInfo> | null>(
    pollKey,
    useCallback(() => getStockInfo(market as Market, code), [market, code]),
    (p) => (p && p.state === "ok" ? INFO_MS : null),
  );
  const investors = usePoll(
    pollKey,
    useCallback(() => getStockInvestors(market as Market, code), [market, code]),
    (p) => (p && p.state === "ok" ? INVESTORS_MS : null),
  );
  const nowLive = liveOf(live);
  const raw = q.current?.kind === "ready" ? q.current.data : null;
  const merged = useMemo(() => (raw ? mergeLive(raw, nowLive) : null), [raw, nowLive]);

  useMinuteRefresh(q.range, nowLive, q.refresh);

  // 코드는 대문자로: 주소도 바꾼다 (/stocks/us/brk-b → /stocks/us/BRK-B)
  useEffect(() => {
    if (rawCode !== code) {
      navigate({ pathname: `/stocks/${rawMarket}/${encodeURIComponent(code)}`, search: location.search }, {
        replace: true,
      });
    }
  }, [rawCode, code, rawMarket, location.search, navigate]);

  const lead = (
    <div className="stocks-col stock-lead">
      <StockSearch />
    </div>
  );

  // 종목을 모를 때(없는 시장, 형식 틀림, 목록에 없음)
  if (!market) return <NoHead lead={lead} title={TEXT.title}>{<p className="stock-status agent-muted">{TEXT.notFound}</p>}</NoHead>;

  const current = q.current;
  const early = earlyState(current, q, lead, TEXT.notFound, TEXT.title);
  if (early !== undefined) return early;

  const ready = current?.kind === "ready" ? merged : null;
  const basics: StockBasics | null = ready ?? (current?.kind === "pricesError" ? current.basics : null);
  if (!basics) return null;
  const facts = info?.state === "ok" ? info.data : null;
  const nameEn = basics.market === "us" ? (facts?.name_en ?? null) : null;
  const codeLine = (
    <p className="stock-code-line">
      {nameEn && <span className="stock-name-en">{nameEn}</span>}
      <span>{basics.code}</span>
      <span>{EXCHANGE[basics.exchange]}</span>
    </p>
  );
  const headWide = wide && ready !== null;
  const badges = facts && <Badges info={facts} className={headWide ? undefined : "badges--line"} />;
  // 4줄: 지금 값이 있으면 장 상태 + 기준 시각, 없으면(키 없음, 불러오는 중, 처음부터 실패) 종가 문장
  const line4 = nowLive ? <MarketState session={nowLive.session} at={nowLive.at} stale={live?.stale || live?.state === "unavailable"} /> : undefined;
  // 시가총액 = 발행주식수 × 지금 가격(S11b). 종목 정보가 없으면 목록 값(D84, 국내만)
  let cap: { wide: string; table: string } | null = null;
  if (ready) {
    const shares = facts?.shares ?? null;
    const value = shares !== null ? shares * ready.last.close : ready.market === "kr" ? ready.market_cap : null;
    if (value != null) {
      cap = ready.market === "us"
        ? { wide: TEXT.usd(formatEok(value)), table: TEXT.usd(formatEok(value)) }
        : { wide: formatEok(value), table: formatCap(value) };
    }
  }
  const items = ready && facts ? infoItems(facts, stockMoney(ready.market).price) : [];
  const wideItems = ready && facts ? infoItems(facts, (v) => formatNum(v, ready.decimals)) : [];
  const liveDay = nowLive?.in_progress && nowLive.bar ? nowLive.bar.date : null;
  return (
    <Page
      title={basics.name}
      focusKey={stockKey}
      lead={lead}
      headingSize={headWide ? "small" : "default"}
      renderHeading={(h1) =>
        headWide ? (
          <StockHead
            h1={h1}
            data={ready}
            money={stockMoney(ready.market)}
            codeLine={codeLine}
            showAmount={ready.market === "kr"}
            cap={cap?.wide}
            badges={badges}
            line4={line4}
            below={<InfoLine key={stockKey} items={wideItems} experience={ready.experience} />}
          />
        ) : (
          h1
        )
      }
    >
      <div className={headWide ? "stocks-col stocks-col--wide" : "stocks-col"}>
        {!headWide && codeLine}
        {!headWide && badges}
        {!ready ? (
          <ErrorLine
            className="stock-head-gap"
            message={TEXT.pricesError}
            retryLabel={TEXT.retry}
            onRetry={q.retry}
            retrying={q.retrying}
          />
        ) : (
          <QuoteBody
            data={ready}
            money={stockMoney(ready.market)}
            q={q}
            relation={ready.relation && <RelationLine relation={ready.relation} />}
            wide={wide}
            line4={line4}
            cap={cap?.table}
            info={items}
            liveDay={liveDay}
            investors={<InvestorPanel key={stockKey} panel={investors} experience={ready.experience} />}
          />
        )}
      </div>
    </Page>
  );
}

/** 이름(h1)을 띄울 수 없는 상태: 불러오는 중, 없음, 오류. 이름을 띄울 수 있으면 undefined */
export function earlyState(
  current: QuoteScreen["current"],
  q: QuoteScreen,
  lead: ReactNode,
  notFound: string,
  title: string,
): ReactNode | undefined {
  if (current === null) {
    return <NoHead lead={lead} title={title}>{q.showLoading && <p className="stock-status agent-muted">{TEXT.loading}</p>}</NoHead>;
  }
  if (current.kind === "notFound") {
    return <NoHead lead={lead} title={title}>{<p className="stock-status agent-muted">{notFound}</p>}</NoHead>;
  }
  if (current.kind === "listingError" || current.kind === "serverError" || (current.kind === "pricesError" && !current.basics)) {
    const message =
      current.kind === "listingError" ? TEXT.listingError : current.kind === "serverError" ? TEXT.serverError : TEXT.pricesError;
    return (
      <NoHead lead={lead} title={title}>
        <ErrorLine className="stock-status" message={message} retryLabel={TEXT.retry} onRetry={q.retry} retrying={q.retrying} />
      </NoHead>
    );
  }
  return undefined;
}

/** h1 없는 상태(불러오는 중, 없는 종목, 오류). 탭 제목은 "종목 - autoTrade" */
function NoHead({ lead, title, children }: { lead: ReactNode; title: string; children?: ReactNode }) {
  usePageTitle(title);
  return (
    <div className="page">
      {lead}
      <div className="stocks-col">{children}</div>
    </div>
  );
}
