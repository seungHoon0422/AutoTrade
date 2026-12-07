import Page from "../components/Page";
import StockSearch from "./StockSearch";
import { TEXT } from "./stockText";
import "../simulation/simulation.css"; // .sim-sr
import "./stocks.css";

/** /stocks: h1 + 검색창 하나. 빈 검색엔 아무 목록도 없다 (D46). */
export default function StocksPage() {
  return (
    <Page title={TEXT.title}>
      <div className="stocks-col stocks-search-block">
        <StockSearch autoFocus />
      </div>
    </Page>
  );
}
