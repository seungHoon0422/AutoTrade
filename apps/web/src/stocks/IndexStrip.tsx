/** /stocks 지수 줄 (S10b.design 1·3절, S9b MarketGrid 대신): 6칸 한 줄(768~1279 3칸×2줄, 767 이하 2칸×3줄).
 * 칸 = 이름 / 값 / 전날 대비 + 오른쪽 위 작은 추이(1개월). 날짜는 칸에 올리면 툴팁. 칸 전체가 지수 화면 입구.
 * 순서 고정, 순위·평가 말 없음. 칸 하나 실패는 그 칸만 "받지 못했어요". 서버 꺼짐은 이 자리에 한 번. */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { getMarket, type MarketItem } from "../api";
import ErrorLine from "../components/ErrorLine";
import LineChart from "../components/LineChart";
import Tooltip from "../components/Tooltip";
import { formatAbsPct, formatDate, formatNum, formatSignedPct } from "../format";
import { indexMoney } from "./money";
import { TEXT } from "./stockText";

type Phase = "loading" | "error" | "ready";

interface IndexStripProps {
  /** 서버에 못 닿았는지 알린다(표가 같은 오류를 또 띄우지 않게) */
  onServerError: (down: boolean) => void;
  /** 다시 시도 누름(표도 같이 다시) */
  onRetry: () => void;
}

export default function IndexStrip({ onServerError, onRetry }: IndexStripProps) {
  const [phase, setPhase] = useState<Phase>("loading");
  const [items, setItems] = useState<MarketItem[]>([]);
  const [retrying, setRetrying] = useState(false);
  const alive = useRef(true);
  const report = useRef(onServerError);
  report.current = onServerError;

  const load = useCallback(async () => {
    try {
      const data = await getMarket();
      if (!alive.current) return;
      setItems(data);
      setPhase("ready");
      report.current(false);
    } catch {
      if (!alive.current) return;
      setPhase("error");
      report.current(true);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    void load();
    return () => {
      alive.current = false;
    };
  }, [load]);

  async function retry() {
    setRetrying(true);
    onRetry();
    await load();
    if (alive.current) setRetrying(false);
  }

  if (phase === "error") {
    return (
      <section className="strip" aria-label={TEXT.marketLabel}>
        <ErrorLine className="strip-error" message={TEXT.serverError} retryLabel={TEXT.retry} onRetry={retry} retrying={retrying} />
      </section>
    );
  }
  return (
    <section className="strip" aria-label={TEXT.marketLabel}>
      <ul className={phase === "loading" ? "strip-list is-wait" : "strip-list"}>
        {phase === "ready" &&
          items.map((item) => (
            <li key={item.code} className="strip-cell">
              <Cell item={item} />
            </li>
          ))}
      </ul>
    </section>
  );
}

function Cell({ item }: { item: MarketItem }) {
  if (item.error || !item.last) {
    return (
      <div className="strip-link">
        <span className="strip-name">{item.name}</span>
        <span className="strip-failed">{TEXT.marketFailed}</span>
      </div>
    );
  }
  const money = indexMoney(item.unit, item.decimals);
  const change = item.change ?? null;
  const pct = item.change_pct ?? null;
  const dir = change === null || change === 0 ? "flat" : change > 0 ? "up" : "down";
  const tone = dir === "up" ? "sim-up" : dir === "down" ? "sim-down" : "";
  const spark = item.spark ?? [];
  const sparkChange = spark.length > 1 ? spark[spark.length - 1][1] - spark[0][1] : 0;
  return (
    <Tooltip text={TEXT.tipCloseOn(formatDate(item.last.date))}>
      <Link to={`/stocks/index/${item.code}`} className="strip-link">
        <span className="strip-name">{item.name}</span>
        <span className="strip-value">{money.price(item.last.close)}</span>
        {change !== null && pct !== null && (
          <>
            <span className={`strip-change ${tone}`} aria-hidden="true">
              <span className="strip-change-abs">
                {change > 0 ? "+" : ""}
                {formatNum(change, item.decimals)} (
              </span>
              {formatSignedPct(pct)}
              <span className="strip-change-abs">)</span>
            </span>
            <span className="sim-sr">
              {TEXT.srMarketItem(formatDate(item.last.date), money.price(item.last.close), formatAbsPct(pct), dir)}
            </span>
          </>
        )}
        <span className="strip-spark" aria-hidden="true">
          {spark.length > 1 && (
            <LineChart values={spark.map((p) => p[1])} tone={sparkChange > 0 ? "up" : sparkChange < 0 ? "down" : "flat"} label="" />
          )}
        </span>
      </Link>
    </Tooltip>
  );
}
