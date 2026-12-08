/** /stocks 시장 6칸 (S9b.design 1·2·4절): 이름·날짜 / 값 / 전날 대비 / 최근 1개월 작은 추이. 칸 전체가 지수 화면 입구.
 * 순서 고정, 순위·평가 말 없음(D46·D89). 칸 하나 실패는 그 칸만 "받지 못했어요". */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { getMarket, type MarketItem } from "../api";
import ErrorLine from "../components/ErrorLine";
import LineChart from "../components/LineChart";
import { formatAbsPct, formatDate, formatNum, formatSignedPct } from "../format";
import { indexMoney } from "./money";
import { TEXT } from "./stockText";

const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "ready";

export default function MarketGrid() {
  const [phase, setPhase] = useState<Phase>("loading");
  const [items, setItems] = useState<MarketItem[]>([]);
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const alive = useRef(true);

  const load = useCallback(async () => {
    try {
      const data = await getMarket();
      if (!alive.current) return;
      setItems(data);
      setPhase("ready");
    } catch {
      if (alive.current) setPhase("error");
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    const timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    void load();
    return () => {
      alive.current = false;
      clearTimeout(timer);
    };
  }, [load]);

  async function retry() {
    setRetrying(true);
    await load();
    if (alive.current) setRetrying(false);
  }

  let body;
  if (phase === "loading") {
    body = showLoading ? <p className="stock-status agent-muted">{TEXT.marketLoading}</p> : null;
  } else if (phase === "error") {
    body = (
      <ErrorLine className="stock-status" message={TEXT.serverError} retryLabel={TEXT.retry} onRetry={retry} retrying={retrying} />
    );
  } else {
    const allFailed = items.every((i) => i.error);
    body = (
      <>
        <ul className="market-grid">
          {items.map((item) => (
            <li key={item.code} className="market-cell">
              <Cell item={item} />
            </li>
          ))}
        </ul>
        {allFailed && (
          <button type="button" className="market-retry" onClick={retry} disabled={retrying}>
            {TEXT.retry}
          </button>
        )}
      </>
    );
  }
  return (
    <section className="market" aria-label={TEXT.marketLabel}>
      {body}
    </section>
  );
}

function Cell({ item }: { item: MarketItem }) {
  const top = (date?: string) => (
    <span className="market-top">
      <span className="market-name">{item.name}</span>
      {date && <span className="market-date">{formatDate(date)}</span>}
    </span>
  );
  if (item.error || !item.last) {
    return (
      <div className="market-link">
        {top()}
        <span className="market-failed">{TEXT.marketFailed}</span>
      </div>
    );
  }
  const money = indexMoney(item.unit, item.decimals);
  const change = item.change ?? null;
  const pct = item.change_pct ?? null;
  const dir = change === null || change === 0 ? "flat" : change > 0 ? "up" : "down";
  const spark = item.spark ?? [];
  const sparkChange = spark.length > 1 ? spark[spark.length - 1][1] - spark[0][1] : 0;
  return (
    <Link to={`/stocks/index/${item.code}`} className="market-link">
      {top(item.last.date)}
      <span className="market-value">{money.price(item.last.close)}</span>
      {change !== null && pct !== null && (
        <>
          <span className={`market-change ${dir === "up" ? "sim-up" : dir === "down" ? "sim-down" : ""}`} aria-hidden="true">
            {change > 0 ? "+" : ""}
            {formatNum(change, item.decimals)} ({formatSignedPct(pct)})
          </span>
          <span className="sim-sr">
            {TEXT.srMarketItem(formatDate(item.last.date), money.price(item.last.close), formatAbsPct(pct), dir)}
          </span>
        </>
      )}
      <div className="market-spark" aria-hidden="true">
        {spark.length > 1 && (
          <LineChart
            values={spark.map((p) => p[1])}
            tone={sparkChange > 0 ? "up" : sparkChange < 0 ? "down" : "flat"}
            label=""
          />
        )}
      </div>
    </Link>
  );
}
