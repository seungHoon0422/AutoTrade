"""종목 화면 조립 (S7a·S7b·S9a·S10c·S11, D70·D75·D76·D81·D84·D102·D111): 형식 → 목록 확인 → Ref → 경로표의 일봉 → chart.py
→ 시가총액 → 거래대금(표 캐시를 읽기만) → 관계 줄. 읽기만.

서버는 사실(값, 날짜, 순번)만 준다. 문구는 프론트. 표시용 시세는 판단에 들어가지 않는다 (D72).
"""
from __future__ import annotations

import json
import logging
import sqlite3
from typing import Any, Callable

from . import backtest, board, chart, guardrails, runs
from .listing import CODE_RE, Listed, ListingSource, Market, find
from .providers.base import Ref
from .providers.registry import Registry

log = logging.getLogger(__name__)

CURRENCY = {"kr": "KRW", "us": "USD"}
DECIMALS = {"kr": 0, "us": 2}  # 국내 주식 0, 미국 주식 2 (D80)
EXPERIENCE = ("beginner", "intermediate", "expert")


class PricesUnavailable(Exception):
    """목록엔 있는데 시세가 없음 → 503 prices_unavailable. 화면이 이름을 띄울 수 있게 종목 기본값을 싣는다."""

    def __init__(self, listed: Listed) -> None:
        super().__init__(listed["code"])
        self.listed = listed


def basics(listed: Listed) -> dict[str, Any]:
    return {k: listed[k] for k in ("market", "exchange", "code", "name")}


def ref(listed: Listed) -> Ref:
    """목록에서 확인한 종목만 외부 호출 대상이 된다 (D76·D90)."""
    return Ref(listed["market"], listed["code"])


def daily(registry: Registry, listed: Listed) -> list[chart.Candle]:
    """표시용 일봉(경로표의 출처, 완성 봉) → 응답 직전 반올림 한 곳 (D80·D108)."""
    _, bars = registry.display_daily(ref(listed))
    return chart.candles(bars, DECIMALS[listed["market"]])


def market_cap(listing: ListingSource, market: Market, code: str, close: int | float) -> dict[str, Any]:
    """국내만: 상장주식수, 시가총액 = 상장주식수 × 마지막 종가 (D81·D84). 못 받으면 둘 다 None (부가 정보)."""
    shares = None
    if market == "kr":
        try:
            shares = listing.shares_of(market, code)
        except Exception:
            log.exception("shares failed (%s/%s)", market, code)
    return {"shares": shares, "market_cap": None if shares is None else int(shares * close)}


def experience(conn: sqlite3.Connection, user_id: int) -> str:
    """화면 기본값용 사용자 경험: 최신 하네스 버전의 profile(생성 때 스냅샷). 에이전트가 없으면 입문."""
    row = conn.execute(
        "SELECT meta FROM harness_versions WHERE user_id = ? ORDER BY version DESC LIMIT 1", (user_id,)
    ).fetchone()
    if row is None:
        return "beginner"
    value = json.loads(row["meta"]).get("profile", {}).get("experience")
    return value if value in EXPERIENCE else "beginner"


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
    registry: Registry,
    market: Market,
    code: str,
    rng: str,
    interval: str = "d",
) -> dict[str, Any] | None:
    """종목 화면 하나. 형식이 틀리거나 목록에 없으면 None (D11). 순서: 형식 → 목록 → 그때만 시세 (D76).
    ListingUnavailable / PricesUnavailable."""
    if not CODE_RE[market].match(code):
        return None
    listed = find(listing, market, code)
    if listed is None:
        return None
    try:
        bars = daily(registry, listed)
    except Exception as e:  # ProviderError 포함: 시세가 없으면 시세 실패 화면
        log.info("quotes unavailable %s/%s: %s", market, code, e)
        raise PricesUnavailable(listed) from None
    if not bars:
        raise PricesUnavailable(listed)
    numbers = chart.view(DECIMALS[market], bars, rng, interval)
    stock: dict[str, Any] = {**basics(listed), "currency": CURRENCY[market], **numbers}
    stock.update(market_cap(listing, market, code, numbers["last"]["close"]))
    # 거래대금 (D102): 종목 메인 표 캐시에 이 종목 행이 있고 기준 시각의 현지 날짜 = 마지막 봉 날짜일 때만. 토스를 부르지 않는다
    stock["amount"] = board.amount_for(market, code, numbers["last"]["date"])
    stock["relation"] = None
    stock["experience"] = "beginner"
    try:  # 부가 정보: 실패해도 화면을 막지 않는다 (D56·D75)
        conn = conn_factory()
        try:
            try:
                stock["relation"] = relation(conn, user_id, market, code)
            except Exception:
                log.exception("relation failed (%s/%s)", market, code)
            stock["experience"] = experience(conn, user_id)
        finally:
            conn.close()
    except Exception:
        log.exception("stock extras failed (%s/%s)", market, code)
    return stock
