/** 홈 맨 위 시장 줄 (S9b.design 3-1절, D87, S11.design 4절): 코스피, S&P 500, 원/달러 환율. 누르면 /stocks.
 * 이름 옆 장 상태(코스피 장 상태, S&P 500 지난 종가, 원/달러 기준 시각). 375는 값 줄 아래 네 번째 줄. 값은 /stocks와 같은 폴링.
 * /api/home과 따로 부른다. 기다리는 동안 자리만 비워 두고, 실패·시간 초과·셋 다 실패면 자리째 접는다(문구 없음).
 * 칸 하나 실패는 그 칸만 빠진다. 시장 평가 말 없음. */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getMarket, type MarketItem } from "../api";
import { formatSignedPct } from "../format";
import MarketState from "../stocks/MarketState";
import { indexMoney } from "../stocks/money";
import { cellValue, useMarketLive } from "../stocks/useMarketLive";
import { TEXT } from "./homeText";

const CODES = ["KS11", "US500", "USDKRW"];

type State = { kind: "waiting" } | { kind: "ready"; items: MarketItem[] } | { kind: "hidden" };

export function useMarketLine(): State {
  const [state, setState] = useState<State>({ kind: "waiting" });
  useEffect(() => {
    let alive = true;
    getMarket()
      .then((all) => {
        if (!alive) return;
        const items = CODES.map((c) => all.find((i) => i.code === c)).filter(
          (i): i is MarketItem => !!i && cellValue(i, undefined)?.pct != null,
        );
        setState(items.length ? { kind: "ready", items } : { kind: "hidden" });
      })
      .catch(() => alive && setState({ kind: "hidden" }));
    return () => {
      alive = false;
    };
  }, []);
  return state;
}

export default function MarketLine({ state }: { state: State }) {
  const live = useMarketLive(state.kind === "ready");
  if (state.kind === "hidden") return null;
  if (state.kind === "waiting") return <div className="home-market home-market-wait" aria-hidden="true" />;
  return (
    <nav className="home-market" aria-label={TEXT.market}>
      <Link to="/stocks" className="home-market-link">
        {state.items.map((item) => {
          const v = cellValue(item, live[item.code]);
          if (!v || v.pct === null) return null;
          const pct = v.pct;
          const cls = pct > 0 ? "sim-up" : pct < 0 ? "sim-down" : "";
          const mstate = v.live ? (
            <MarketState className="home-market-state" session={v.live.session} at={v.live.at} stale={v.stale} />
          ) : v.lastClose ? (
            <MarketState className="home-market-state" lastCloseDay={v.day} />
          ) : null;
          return (
            <span key={item.code} className="home-market-cell">
              <span className="home-market-top">
                <span className="home-market-name">{item.name}</span>
                {mstate}
              </span>
              <span className="home-market-nums">
                <span className="home-market-value">{indexMoney(item.unit, item.decimals).price(v.value)}</span>
                <span className={`home-market-pct ${cls}`}>{formatSignedPct(pct)}</span>
              </span>
            </span>
          );
        })}
        <span className="sim-sr">{TEXT.marketLink}</span>
      </Link>
    </nav>
  );
}
