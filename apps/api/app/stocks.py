"""종목 화면 조립 (S7a·S7b, D70·D73·D75·D76): 형식 → 목록 확인 → 표시용 시세 → 숫자 → 관계 줄. 읽기만.

서버는 사실(값, 날짜, 순번)만 준다. 문구는 프론트. 표시용 시세는 판단에 들어가지 않는다 (D72).
"""
from __future__ import annotations

import calendar
import json
import logging
import sqlite3
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable, Literal

from . import backtest, guardrails, runs
from .listing import CODE_RE, Listed, ListingSource, Market, find
from .prices import Bar, QuoteSource

log = logging.getLogger(__name__)

Range = Literal["1m", "3m", "1y", "5y"]
RANGE_MONTHS: dict[str, int] = {"1m": 1, "3m": 3, "1y": 12, "5y": 60}
CURRENCY = {"kr": "KRW", "us": "USD"}


class PricesUnavailable(Exception):
    """목록엔 있는데 시세가 없음 → 503 prices_unavailable. 화면이 이름을 띄울 수 있게 종목 기본값을 싣는다."""

    def __init__(self, listed: Listed) -> None:
        super().__init__(listed["code"])
        self.listed = listed


def basics(listed: Listed) -> dict[str, Any]:
    return {k: listed[k] for k in ("market", "exchange", "code", "name")}


def _num(market: str, value: Decimal) -> int | float:
    return int(value) if market == "kr" else float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _diff(market: str, frm: int | float, to: int | float) -> tuple[int | float, float]:
    """(to − from, 그 %, 소수 2자리). 저장된 값에서 계산 (D73)."""
    a, b = Decimal(str(frm)), Decimal(str(to))
    change = b - a
    pct = (change / a * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return _num(market, change), float(pct)


def _point(bar: Bar) -> dict[str, Any]:
    return {"date": bar[0], "close": bar[1]}


def head(listed: Listed, bars: list[Bar]) -> dict[str, Any]:
    """머리: 마지막 봉, 직전 봉, 그 차이. 봉이 하나면 prev·change는 None."""
    market = listed["market"]
    last = bars[-1]
    prev = bars[-2] if len(bars) > 1 else None
    change, pct = _diff(market, prev[1], last[1]) if prev else (None, None)
    return {
        **basics(listed),
        "currency": CURRENCY[market],
        "last": _point(last),
        "prev": _point(prev) if prev else None,
        "change": change,
        "change_pct": pct,
    }


def range_start(last_day: str, months: int) -> str:
    """마지막 봉 날짜에서 달력으로 months개월 전. 말일이 넘치면 그 달 말일 (D73)."""
    d = date.fromisoformat(last_day)
    total = d.year * 12 + (d.month - 1) - months
    y, m = divmod(total, 12)
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1])).isoformat()


def chart(market: str, bars: list[Bar], rng: str) -> dict[str, Any]:
    """기간 시작 이상 봉 전부(줄이지 않음). 최고·최저는 종가 기준, 같으면 이른 날짜 (D73)."""
    start = range_start(bars[-1][0], RANGE_MONTHS[rng])
    points = [b for b in bars if b[0] >= start]
    high = low = points[0]
    for b in points[1:]:
        if b[1] > high[1]:
            high = b
        if b[1] < low[1]:
            low = b
    change, pct = _diff(market, points[0][1], points[-1][1])
    return {
        "range": rng,
        "points": [[d, p] for d, p in points],
        "first": _point(points[0]),
        "last": _point(points[-1]),
        "high": _point(high),
        "low": _point(low),
        "change": change,
        "change_pct": pct,
    }


def relation(conn: sqlite3.Connection, user_id: int, market: str, code: str) -> dict[str, Any] | None:
    """내 에이전트와의 관계 (D75). 최신 하네스 시장 = 이 종목 시장일 때만. 후보도 기록도 없으면 None."""
    hv = conn.execute(
        "SELECT files FROM harness_versions WHERE user_id = ? ORDER BY version DESC LIMIT 1", (user_id,)
    ).fetchone()
    if hv is None:
        return None
    try:
        agent_market = backtest.parse_strategy(json.loads(hv["files"])["strategy.yaml"]).market
    except backtest.StrategyError:
        return None
    if agent_market != market:
        return None
    try:
        uni = guardrails.universe(agent_market)  # D21 읽기만
    except RuntimeError:
        return None
    candidate = any(s["code"] == code for s in uni["symbols"])
    run = runs.latest(conn, user_id)  # backtest만 (D53)
    trades = []
    if run is not None and run["market"] == market:
        trades = [
            {"t": t, "date": tr["date"], "action": tr["action"]}
            for t, tr in enumerate(run["trades"])
            if tr["code"] == code
        ]
    if not candidate and not trades:
        return None
    return {
        "candidate": candidate,
        "universe_as_of": uni["as_of"],
        "run": None if not trades else {"id": run["id"], "period": run["period"], "trades": trades},  # type: ignore[index]
    }


def view(
    conn_factory: Callable[[], sqlite3.Connection],
    user_id: int,
    listing: ListingSource,
    quotes: QuoteSource,
    market: Market,
    code: str,
    rng: str,
) -> dict[str, Any] | None:
    """종목 화면 하나. 형식이 틀리거나 목록에 없으면 None (D11). 순서: 형식 → 목록 → 그때만 시세 (D76).
    ListingUnavailable / PricesUnavailable."""
    if not CODE_RE[market].match(code):
        return None
    listed = find(listing, market, code)
    if listed is None:
        return None
    try:
        bars = quotes.daily(market, code)
    except Exception as e:  # PriceError 포함: 시세가 없으면 시세 실패 화면
        log.info("quotes unavailable %s/%s: %s", market, code, e)
        raise PricesUnavailable(listed) from None
    if not bars:
        raise PricesUnavailable(listed)
    stock = head(listed, bars)
    stock["chart"] = chart(market, bars, rng)
    try:  # 부가 정보: 실패해도 화면을 막지 않는다 (D56·D75)
        conn = conn_factory()
        try:
            stock["relation"] = relation(conn, user_id, market, code)
        finally:
            conn.close()
    except Exception:
        log.exception("relation failed (%s/%s)", market, code)
        stock["relation"] = None
    return stock
