"""시장: 지수 5개와 원/달러 (S9b·S11, D86·D87·D91·D111). 고정 표 6개만 외부 호출 대상이 된다 (D76).

표 = 우리 코드(Ref) + 이름. 출처는 경로표(registry)가 정한다: 미국 지수·환율 봉은 FDR(D106).
공급자 심볼(`USD/KRW`, `KOSPI`)은 각 공급자 안 변환표에만 있다. 표시용이라 판단에 안 들어간다 (D72·D90). 읽기만.
"""
from __future__ import annotations

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable, NamedTuple

from . import chart, stocks
from .providers.base import Ref
from .providers.registry import Registry

log = logging.getLogger(__name__)


class Entry(NamedTuple):
    code: str
    name: str
    kind: str  # "index" | "fx"
    unit: str  # "point" | "KRW"
    ref: Ref
    decimals: int = 2  # 지수·환율 2 (D80)


def _entry(scope: str, code: str, name: str, kind: str, unit: str) -> Entry:
    return Entry(code, name, kind, unit, Ref(scope, code))  # type: ignore[arg-type]


# 순서 = 화면 칸 순서 (스펙 고정)
TABLE: tuple[Entry, ...] = (
    _entry("kr_index", "KS11", "코스피", "index", "point"),
    _entry("kr_index", "KQ11", "코스닥", "index", "point"),
    _entry("us_index", "US500", "S&P 500", "index", "point"),
    _entry("us_index", "IXIC", "나스닥", "index", "point"),
    _entry("us_index", "DJI", "다우", "index", "point"),
    _entry("fx", "USDKRW", "원/달러 환율", "fx", "KRW"),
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


def _daily(registry: Registry, entry: Entry) -> list[chart.Candle]:
    _, bars = registry.display_daily(entry.ref)
    return chart.candles(bars, entry.decimals)


def _item(entry: Entry, daily: list) -> dict[str, Any]:
    """칸 하나: 마지막 값, 전날 대비, 최근 1개월 종가(D73 기간 시작 규칙)."""
    last = daily[-1]
    prev = daily[-2] if len(daily) > 1 else None
    change, pct = chart.diff(entry.decimals, prev[4], last[4]) if prev else (None, None)
    start = chart.range_start(last[0], 1)
    return {
        **basics(entry),
        "decimals": entry.decimals,
        "last": {"date": last[0], "close": last[4]},
        "prev": {"date": prev[0], "close": prev[4]} if prev else None,
        "change": change,
        "change_pct": pct,
        "spark": [[b[0], b[4]] for b in daily if b[0] >= start],
    }


def items(registry: Registry, wait_s: float = WAIT_S) -> list[dict[str, Any]]:
    """6칸, 늘 표 순서. 칸마다 실패·시간 초과면 error만. 6개를 동시에 받는다."""
    futures = [_POOL.submit(_daily, registry, e) for e in TABLE]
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
        except Exception as e:  # ProviderError·시간 초과 → 그 칸만
            log.info("market item unavailable %s: %s", entry.code, e)
            out.append({**basics(entry), "decimals": entry.decimals, "error": "prices_unavailable"})
    return out


def view(
    conn_factory: Callable[[], sqlite3.Connection],
    user_id: int,
    registry: Registry,
    code: str,
    rng: str,
    interval: str,
) -> dict[str, Any] | None:
    """지수 화면 하나. 표에 없으면 None(외부 호출 0). PricesUnavailable."""
    entry = BY_CODE.get(code)
    if entry is None:
        return None
    try:
        daily = _daily(registry, entry)
    except Exception as e:
        log.info("index unavailable %s: %s", code, e)
        raise PricesUnavailable(entry) from None
    if not daily:
        raise PricesUnavailable(entry)
    index: dict[str, Any] = {**basics(entry), "currency": CURRENCY[entry.unit],
                             **chart.view(entry.decimals, daily, rng, interval), "experience": "beginner"}
    try:  # 부가 정보 (D91)
        conn = conn_factory()
        try:
            index["experience"] = stocks.experience(conn, user_id)
        finally:
            conn.close()
    except Exception:
        log.exception("index experience failed (%s)", code)
    return index
