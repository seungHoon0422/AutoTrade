/** /stocks 지수 줄 (S10b.design 1·3절, S11.design 4절): 6칸 한 줄(768~1279 3칸×2줄, 767 이하 2칸×3줄).
 * 칸 = 이름 / 값 / 전날 대비 + 장 상태(MarketState) + 오른쪽 위 작은 추이(1개월). 코스피·코스닥·원/달러는 지금 값(30·60초),
 * 미국 지수는 "지난 종가"와 날짜 툴팁. 지금 값이 없으면(키 없음) S10b 그대로 날짜 툴팁. 칸 전체가 지수 화면 입구.
 * 순서 고정, 순위·평가 말 없음. 칸 하나 실패는 그 칸만 "받지 못했어요". 서버 꺼짐은 이 자리에 한 번. */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { getMarket, type Live, type MarketItem, type Panel } from "../api";
import ErrorLine from "../components/ErrorLine";
import LineChart from "../components/LineChart";
import Tooltip from "../components/Tooltip";
import { formatAbsPct, formatDate, formatNum, formatSignedPct } from "../format";
import MarketState from "./MarketState";
import { indexMoney } from "./money";
import { TEXT } from "./stockText";
import { cellValue, useMarketLive } from "./useMarketLive";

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
  const live = useMarketLive(phase === "ready");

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
              <Cell item={item} polled={live[item.code]} />
            </li>
          ))}
      </ul>
    </section>
  );
}

function Cell({ item, polled }: { item: MarketItem; polled?: Panel<Live> }) {
  const v = cellValue(item, polled);
  if (!v) {
    return (
      <div className="strip-link">
        <span className="strip-name">{item.name}</span>
        <span className="strip-failed">{TEXT.marketFailed}</span>
      </div>
    );
  }
  const money = indexMoney(item.unit, item.decimals);
  const { change, pct } = v;
  const dir = change === null || change === 0 ? "flat" : change > 0 ? "up" : "down";
  const tone = dir === "up" ? "sim-up" : dir === "down" ? "sim-down" : "";
  const spark = item.spark ?? [];
  const sparkChange = spark.length > 1 ? spark[spark.length - 1][1] - spark[0][1] : 0;
  const state = v.live ? (
    <MarketState className="strip-state" session={v.live.session} at={v.live.at} stale={v.stale} />
  ) : v.lastClose ? (
    <MarketState className="strip-state" lastCloseDay={v.day} />
  ) : null;
  const link = (
    <Link to={`/stocks/index/${item.code}`} className="strip-link">
      <span className="strip-name">{item.name}</span>
      <span className="strip-value">{money.price(v.value)}</span>
      <span className="strip-line3">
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
            <span className="sim-sr">{TEXT.srMarketItem(formatDate(v.day), money.price(v.value), formatAbsPct(pct), dir)}</span>
          </>
        )}
        {state}
      </span>
      <span className="strip-spark" aria-hidden="true">
        {spark.length > 1 && (
          <LineChart values={spark.map((p) => p[1])} tone={sparkChange > 0 ? "up" : sparkChange < 0 ? "down" : "flat"} label="" />
        )}
      </span>
    </Link>
  );
  // 지금 값이 아니면(키 없음) S10b 날짜 툴팁. 미국 지수는 상태 라벨이 툴팁을 맡는다
  return v.live || v.lastClose ? link : <Tooltip text={TEXT.tipCloseOn(formatDate(v.day))}>{link}</Tooltip>;
}
