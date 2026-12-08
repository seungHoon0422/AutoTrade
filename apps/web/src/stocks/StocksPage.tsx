import Page from "../components/Page";
import MarketGrid from "./MarketGrid";
import StockSearch from "./StockSearch";
import { TEXT } from "./stockText";
import "../agent/agent.css"; // .agent-muted
import "../simulation/simulation.css"; // .sim-sr, .sim-up, .sim-down
import "./stocks.css";

/** /stocks: h1 + 검색창 + 시장 6칸(S9b). 빈 검색엔 종목 목록이 없다 (D46). */
export default function StocksPage() {
  return (
    <Page title={TEXT.title}>
      <div className="stocks-col stocks-search-block">
        <StockSearch autoFocus />
        <MarketGrid />
      </div>
    </Page>
  );
}
