import { useParams } from "react-router-dom";
import { getMarketIndex, IndexPricesError, type IndexBasics, type IndexView } from "../api";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import { useMedia, WIDE } from "../components/useMedia";
import { indexMoney } from "./money";
import QuoteBody from "./QuoteBody";
import { earlyState } from "./StockPage";
import StockHead from "./StockHead";
import StockSearch from "./StockSearch";
import { TEXT } from "./stockText";
import { useQuoteScreen, type Failure } from "./useQuoteScreen";
import "../agent/agent.css"; // .agent-big, .agent-muted
import "../simulation/simulation.css"; // .sim-up, .sim-down, .sim-sr, .sim-nowrap
import "./stocks.css";

function indexFailure(e: unknown): Failure<IndexBasics> {
  if (e instanceof IndexPricesError) return { kind: "pricesError", basics: e.index };
  return { kind: "serverError" };
}

/** /stocks/index/:code (S9b). 종목 화면과 같은 부품. 코드 줄·시가총액·관계 줄 없음.
 * 고정 6개 밖 코드는 서버가 null(외부 호출 0, D86) → "이 지수를 찾을 수 없어요." */
export default function IndexPage() {
  const { code = "" } = useParams();
  const wide = useMedia(WIDE); // 1280 이상: 머리 한 줄 + [차트 | 패널] (S10c)
  const q = useQuoteScreen<IndexView, IndexBasics>({
    key: `index/${code}`,
    enabled: code !== "",
    load: (range, interval) => getMarketIndex(code, range, interval),
    fail: indexFailure,
  });

  const lead = (
    <div className="stocks-col stock-lead">
      <StockSearch />
    </div>
  );
  const current = q.current;
  const early = earlyState(current, q, lead, TEXT.indexNotFound, TEXT.title);
  if (early !== undefined) return early;

  const ready = current?.kind === "ready" ? current.data : null;
  const basics: IndexBasics | null = ready ?? (current?.kind === "pricesError" ? current.basics : null);
  if (!basics) return null;
  const headWide = wide && ready !== null;
  return (
    <Page
      title={basics.name}
      focusKey={`index/${code}`}
      lead={lead}
      headingSize={headWide ? "small" : "default"}
      renderHeading={(h1) => (headWide ? <StockHead h1={h1} data={ready} money={indexMoney(ready.unit, ready.decimals)} /> : h1)}
    >
      <div className={headWide ? "stocks-col stocks-col--wide" : "stocks-col"}>
        {!ready ? (
          <ErrorLine
            className="stock-head-gap"
            message={TEXT.pricesError}
            retryLabel={TEXT.retry}
            onRetry={q.retry}
            retrying={q.retrying}
          />
        ) : (
          <QuoteBody data={ready} money={indexMoney(ready.unit, ready.decimals)} q={q} wide={wide} />
        )}
      </div>
    </Page>
  );
}
