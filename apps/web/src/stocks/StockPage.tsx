import { useCallback, useEffect, useMemo, useRef, type ReactNode } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  getStock,
  getStockInfo,
  getStockLive,
  getStockSectors,
  ListingUnavailableError,
  StockPricesError,
  type Live,
  type Market,
  type Panel,
  type Stock,
  type StockBasics,
  type StockInfo,
  type Sectors,
} from "../api";
import { formatCap, formatEok, formatNum } from "../format";
import Badges from "./Badge";
import DailyTable from "./DailyTable";
import InfoLine, { infoItems } from "./InfoLine";
import FlowPanel from "./FlowPanel";
import { liveOf, mergeLive, minuteTail, nextDelay } from "./liveMath";
import MarketState from "./MarketState";
import OrderBook from "./OrderBook";
import { panelOf, type PanelTab } from "./panelMath";
import PanelTabs from "./PanelTabs";
import SectorPanel from "./SectorPanel";
import { usePoll } from "./usePoll";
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
const SECTOR_RETRY_MS = 60_000;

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
  const [params] = useSearchParams();

  const enabled = market !== null && rawCode === code;
  const q = useQuoteScreen<Stock, StockBasics>({
    key: stockKey,
    enabled,
    load: (range, interval) => getStock(market as Market, code, range, interval),
    fail: stockFailure,
  });

  // 지금 값(S11a) 15초(장 열림) / 다음 상태 바뀔 때(닫힘), 종목 정보(S11b) 5분. 투자자별 매매·동향·호가는 패널 탭 안에서(보일 때만).
  // 1일 화면이면 같은 /live 응답에 분봉 꼬리를 받는다(S12c, D122: 상세 전체 다시 받기 안 함)
  const pollKey = enabled ? stockKey : null;
  const tail = useRef<string | null>(null);
  const live = usePoll<Panel<Live> | null>(
    pollKey,
    useCallback(() => getStockLive(market as Market, code, tail.current), [market, code]),
    nextDelay,
  );
  const info = usePoll<Panel<StockInfo> | null>(
    pollKey,
    useCallback(() => getStockInfo(market as Market, code), [market, code]),
    (p) => (p && p.state === "ok" ? INFO_MS : null),
  );
  // 섹터(S12g): 섹터 탭을 보일지(안 속하면 탭 없음) 알려고 한 번. 저장본이 아직 없으면(배경 저장 중) 60초 뒤 다시
  const sectorsBase = usePoll<Panel<Sectors> | null>(
    pollKey,
    useCallback(() => getStockSectors(market as Market, code), [market, code]),
    (p) => (p && p.state === "unavailable" && !p.data ? SECTOR_RETRY_MS : null),
  );
  const nowLive = liveOf(live);
  const raw = q.current?.kind === "ready" ? q.current.data : null;
  // 덧씌운 값을 쌓아 간다(분봉 꼬리가 응답마다 이어 붙게). 새 상세 응답(기간·봉 바꿈)이 오면 처음부터
  const acc = useRef<{ raw: Stock; data: Stock } | null>(null);
  const merged = useMemo(() => {
    if (!raw) return null;
    const data = mergeLive(acc.current?.raw === raw ? acc.current.data : raw, nowLive);
    acc.current = { raw, data };
    return data;
  }, [raw, nowLive]);
  tail.current = minuteTail(merged?.chart);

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
  // 오른쪽 패널 탭 (S12e~g): 일별 시세 / 호가 / 동향 / 섹터. 고른 탭 내용만 화면에 있다(안 보이는 탭은 부르지 않음).
  // 섹터에 안 속한 종목(ETF 등)은 섹터 탭 없음
  const noSector = sectorsBase?.state === "ok" && sectorsBase.data?.groups.length === 0;
  const tabs: PanelTab[] = noSector ? ["daily", "book", "flow"] : ["daily", "book", "flow", "sector"];
  const tab = panelOf(params.get("panel"), tabs);
  const panel = ready && (
    <section className="stock-panel">
      <PanelTabs tabs={tabs} current={tab} />
      {tab === "daily" && (
        <DailyTable decimals={ready.decimals} days={ready.days} open onToggle={q.toggleDaily} panel={wide} inTab liveDay={liveDay} />
      )}
      {tab === "book" && (
        <OrderBook
          key={stockKey}
          market={ready.market}
          code={ready.code}
          experience={ready.experience}
          price={ready.last.close}
          prevClose={ready.prev?.close ?? null}
          decimals={ready.decimals}
        />
      )}
      {tab === "flow" && <FlowPanel key={stockKey} market={ready.market} code={ready.code} experience={ready.experience} />}
      {tab === "sector" && (
        <SectorPanel
          key={stockKey}
          market={ready.market}
          code={ready.code}
          experience={ready.experience}
          base={sectorsBase}
          session={nowLive?.session ?? null}
        />
      )}
    </section>
  );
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
            panel={panel}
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
