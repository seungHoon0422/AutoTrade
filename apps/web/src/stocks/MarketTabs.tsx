/** 종목 표 국내/미국 (S11.design 5절): 링크 2개, 주소(?market=us)에 남아 새로고침 유지. 20/700, 고른 쪽 ink-900, 아닌 쪽 ink-500.
 * 밑줄·바탕 없음. 정렬 탭은 그대로 따라간다. */
import { Link } from "react-router-dom";
import type { BoardSort, Market } from "../api";
import { TEXT } from "./stockText";

export function boardPath(market: Market, sort: BoardSort): string {
  const p = new URLSearchParams();
  if (market === "us") p.set("market", "us");
  if (sort !== "amount") p.set("sort", sort);
  const q = p.toString();
  return q ? `/stocks?${q}` : "/stocks";
}

export default function MarketTabs({ market, sort }: { market: Market; sort: BoardSort }) {
  const tabs: [Market, string][] = [
    ["kr", TEXT.tabKr],
    ["us", TEXT.tabUs],
  ];
  return (
    <nav className="market-tabs" aria-label={TEXT.marketTabs}>
      {tabs.map(([m, label]) => (
        <Link key={m} to={boardPath(m, sort)} replace className="market-tab" aria-current={m === market ? "page" : undefined}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
