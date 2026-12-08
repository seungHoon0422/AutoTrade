"""시장: 지수 5개와 원/달러 (S9b, D86·D87·D91). 고정 표 6개만 외부 호출 대상이 된다 (D76).

주소의 코드는 이 표를 찾는 키로만 쓴다. FDR 심볼·파일 경로는 표의 Instrument에서만 나온다(`USD/KRW`의 `/`도 여기서 막힘).
표시용이라 판단에 안 들어간다 (D72·D90). 읽기만.
"""
from __future__ import annotations

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable, NamedTuple

from . import chart, stocks
from .prices import Instrument, QuoteSource

log = logging.getLogger(__name__)


class Entry(NamedTuple):
    code: str
    name: str
    kind: str  # "index" | "fx"
    unit: str  # "point" | "KRW"
    inst: Instrument


def _entry(code: str, symbol: str, name: str, kind: str, unit: str, rule: str) -> Entry:
    return Entry(code, name, kind, unit, Instrument(folder="index", code=code, symbol=symbol, close_rule=rule, decimals=2))


# 순서 = 화면 칸 순서 (스펙 고정)
TABLE: tuple[Entry, ...] = (
    _entry("KS11", "KS11", "코스피", "index", "point", "kr"),
    _entry("KQ11", "KQ11", "코스닥", "index", "point", "kr"),
    _entry("US500", "US500", "S&P 500", "index", "point", "us"),
    _entry("IXIC", "IXIC", "나스닥", "index", "point", "us"),
    _entry("DJI", "DJI", "다우", "index", "point", "us"),
    _entry("USDKRW", "USD/KRW", "원/달러 환율", "fx", "KRW", "fx"),
)
BY_CODE = {e.code: e for e in TABLE}
CURRENCY = {"point": None, "KRW": "KRW"}

WAIT_S = 12  # /api/market 전체 기다림 (D87). 못 끝낸 칸은 error, 받기는 배경에서 계속
_POOL = ThreadPoolExecutor(max_workers=len(TABLE), thread_name_prefix="market")


class PricesUnavailable(Exception):
    def __init__(self, entry: Entry) -> None:
        super().__init__(entry.code)
        self.entry = entry


def basics(entry: Entry) -> dict[str, Any]:
    return {"code": entry.code, "name": entry.name, "kind": entry.kind, "unit": entry.unit}


def _item(entry: Entry, daily: list) -> dict[str, Any]:
    """칸 하나: 마지막 값, 전날 대비, 최근 1개월 종가(D73 기간 시작 규칙)."""
    last = daily[-1]
    prev = daily[-2] if len(daily) > 1 else None
    change, pct = chart.diff(entry.inst.decimals, prev[4], last[4]) if prev else (None, None)
    start = chart.range_start(last[0], 1)
    return {
        **basics(entry),
        "decimals": entry.inst.decimals,
        "last": {"date": last[0], "close": last[4]},
        "prev": {"date": prev[0], "close": prev[4]} if prev else None,
        "change": change,
        "change_pct": pct,
        "spark": [[b[0], b[4]] for b in daily if b[0] >= start],
    }


def items(quotes: QuoteSource, wait_s: float = WAIT_S) -> list[dict[str, Any]]:
    """6칸, 늘 표 순서. 칸마다 실패·시간 초과면 error만. 6개를 동시에 받는다."""
    futures = [_POOL.submit(quotes.daily, e.inst) for e in TABLE]
    wait(futures, timeout=wait_s)
    out = []
    for entry, future in zip(TABLE, futures):
        try:
            if not future.done():
                raise TimeoutError("still fetching")
            daily = future.result()
            if not daily:
                raise ValueError("empty")
            out.append(_item(entry, daily))
        except Exception as e:  # PriceError·시간 초과 → 그 칸만
            log.info("market item unavailable %s: %s", entry.code, e)
            out.append({**basics(entry), "decimals": entry.inst.decimals, "error": "prices_unavailable"})
    return out


def view(
    conn_factory: Callable[[], sqlite3.Connection],
    user_id: int,
    quotes: QuoteSource,
    code: str,
    rng: str,
    interval: str,
) -> dict[str, Any] | None:
    """지수 화면 하나. 표에 없으면 None(외부 호출 0). PricesUnavailable."""
    entry = BY_CODE.get(code)
    if entry is None:
        return None
    try:
        daily = quotes.daily(entry.inst)
    except Exception as e:
        log.info("index unavailable %s: %s", code, e)
        raise PricesUnavailable(entry) from None
    if not daily:
        raise PricesUnavailable(entry)
    index: dict[str, Any] = {**basics(entry), "currency": CURRENCY[entry.unit],
                             **chart.view(entry.inst, daily, rng, interval), "experience": "beginner"}
    try:  # 부가 정보 (D91)
        conn = conn_factory()
        try:
            index["experience"] = stocks.experience(conn, user_id)
        finally:
            conn.close()
    except Exception:
        log.exception("index experience failed (%s)", code)
    return index
