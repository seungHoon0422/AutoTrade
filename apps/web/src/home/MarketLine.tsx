/** 홈 맨 위 시장 줄 (S9b.design 3-1절, D87): 코스피, S&P 500, 원/달러 환율. 누르면 /stocks.
 * /api/home과 따로 부른다. 기다리는 동안 자리만 비워 두고, 실패·시간 초과·셋 다 실패면 자리째 접는다(문구 없음).
 * 칸 하나 실패는 그 칸만 빠진다. 시장 평가 말 없음. */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getMarket, type MarketItem } from "../api";
import { formatSignedPct } from "../format";
import { indexMoney } from "../stocks/money";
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
          (i): i is MarketItem => !!i && !i.error && !!i.last && i.change_pct !== null && i.change_pct !== undefined,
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
  if (state.kind === "hidden") return null;
  if (state.kind === "waiting") return <div className="home-market home-market-wait" aria-hidden="true" />;
  return (
    <nav className="home-market" aria-label={TEXT.market}>
      <Link to="/stocks" className="home-market-link">
        {state.items.map((item) => {
          const pct = item.change_pct as number;
          const cls = pct > 0 ? "sim-up" : pct < 0 ? "sim-down" : "";
          return (
            <span key={item.code} className="home-market-cell">
              <span className="home-market-name">{item.name}</span>
              <span className="home-market-nums">
                <span className="home-market-value">{indexMoney(item.unit, item.decimals).price(item.last!.close)}</span>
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
