"""FDR 종목 목록 받기 (옛 listing.py의 받는 부분, D67·D84). 파일 캐시·검색(D68·D69)은 app/listing.py에 그대로.

국내 = StockListing('KRX')의 KOSPI·KOSDAQ(GLOBAL 포함), `Stocks` = 상장주식수(D84). 미국 = NASDAQ·NYSE.
FDR 목록은 주식 목록이라 kind는 "stock"으로 둔다(ETF·ETN 목록은 따로라 여기 안 들어옴).
"""
from __future__ import annotations

import re
from typing import Any, Callable, Iterable

from ..base import Market, Ref, StockBrief

CODE_RE = {"kr": re.compile(r"^[0-9A-Z]{6}$"), "us": re.compile(r"^[A-Z]{1,5}(-[A-Z])?$")}
KR_EXCHANGES = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ", "KOSDAQ GLOBAL": "KOSDAQ"}  # KONEX 제외


def _shares(value: Any) -> int | None:
    """상장주식수: 숫자가 아니거나 0 이하·NaN → None."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if n != n or n <= 0:
        return None
    return int(n)


def kr_rows(records: Iterable[dict[str, Any]]) -> list[StockBrief]:
    """StockListing('KRX') 행 → StockBrief. 6자리 영숫자 코드, KOSPI·KOSDAQ만, 중복은 먼저 온 것."""
    out: list[StockBrief] = []
    seen: set[str] = set()
    for r in records:
        code = str(r.get("Code", "")).strip().upper()
        exchange = KR_EXCHANGES.get(str(r.get("Market", "")).strip())
        name = str(r.get("Name", "")).strip()
        if exchange is None or not name or not CODE_RE["kr"].match(code) or code in seen:
            continue
        seen.add(code)
        out.append(StockBrief(Ref("kr", code), name, "stock", code[5] == "0", exchange, _shares(r.get("Stocks"))))
    return out


def us_rows(by_exchange: Iterable[tuple[str, Iterable[dict[str, Any]]]]) -> list[StockBrief]:
    """StockListing('NASDAQ'·'NYSE') 행 → StockBrief. 공백·점 → `-`, 형식 밖 버림, 중복은 먼저 온 것 (D67)."""
    out: list[StockBrief] = []
    seen: set[str] = set()
    for exchange, records in by_exchange:
        for r in records:
            code = re.sub(r"[ .]+", "-", str(r.get("Symbol", "")).strip().upper())
            name = str(r.get("Name", "")).strip()
            if not name or not CODE_RE["us"].match(code) or code in seen:
                continue
            seen.add(code)
            out.append(StockBrief(Ref("us", code), name, "stock", True, exchange))
    return out


def fdr_listing(market: Market) -> list[StockBrief]:
    import FinanceDataReader as fdr  # 지연 import (D35)

    if market == "kr":
        return kr_rows(fdr.StockListing("KRX").to_dict("records"))
    return us_rows((ex, fdr.StockListing(ex).to_dict("records")) for ex in ("NASDAQ", "NYSE"))


class FdrUniverse:
    """ListingFeed. 시간 제한·파일 캐시는 부르는 쪽(listing.py)."""

    def __init__(self, fetch: Callable[[Market], list[StockBrief]] = fdr_listing) -> None:
        self.fetch = fetch

    def universe(self, market: Market) -> list[StockBrief]:
        return self.fetch(market)
