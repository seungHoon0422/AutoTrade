"""종목 메인 표 (S10b·S11, D93~D101·D111): 정렬 탭 5개(거래대금·거래량·상승률·하락률·시가총액), 행 20, 기준 시각.

- 출처: 경로표의 RankingFeed(지금 토스, D94). 시가총액 탭은 순위가 없어 계산(D95): 같은 출처의 현재가·종목 정보·일봉.
  이름·거래소는 목록(D67), 국내 상장주식수는 D84.
- 거르기(D94): ① 목록에 없는 코드(KONEX 등)와 목록 종류가 ETF·ETN(토스 목록은 ETF도 담음, S11f) ② 국내 우선주(코드 6번째 글자 ≠ 0)
  ③ 국내 이름에 "스팩" ④ 거래량 0
  → 앞 20행, 순위 다시 1~20. 우리가 고르는 기준(유의 종목 빼기 등)은 만들지 않는다(D93).
- 캐시(D98·D121): 메모리만, 키 (출처, 키 주인, market, sort), 장 열림 10초(시가총액 탭 30초)·닫힘 다음 상태 바뀔 때까지
  (최대 1시간)·장 상태 모름 30초, 같은 키 동시 요청은 한 번. 실패하면 직전 값 + stale, 없으면 unavailable.
  키가 없으면 not_connected(외부 호출 0). 시세 원본을 파일에 쌓지 않는다(D92 본인용). 시가총액 후보 목록만 하루 1번 파일.
- 가짜 모드(D99): 가짜 공급자가 fixtures/fake_stocks.json "board"에서 순위를 계산 → 같은 조립 코드를 탄다.
  정렬: 값 큰 순(하락률은 작은 순), 같으면 코드 오름차순. 상승률 탭은 오른 종목만, 하락률 탭은 내린 종목만.
  가짜 모드는 후보 목록도 파일에 안 쓴다(메모리).
- 미국 탭(S11f): 같은 순위 기능 marketCountry=US. 거래대금 통화는 공급자가 판정(amount_currency, 토스는 원화 환산).
  장 상태(session)를 같이 낸다(표 위 기준 시각 옆).
- 상장주식수로 줄 세우는 곳은 cap_order() 한 함수뿐(D100). 표시용이라 판단에 안 들어간다(D72·D90). 읽기만.
- 등락률(D134): 순위 응답의 기준가(국내 = NXT 포함 전날 마지막 체결가, 미국도 일부 종목 종가와 0.01 다름)가 아니라
  **전날 정규장 종가** 대비. 종가는 상세 머리와 같은 함수(stocks.prev_close: 완성 일봉 파일 캐시 → 없으면 recent_daily 1회),
  그날 메모리. 못 받은 행 = null(순위 값을 섞지 않음) + 응답 pending. 받기는 배경 1줄(키 주인·시장당 순차),
  요청은 3초까지만 기다린다. 순서는 순위 그대로(순위 뜻 = 토스 기준). 국내·미국 같은 규칙.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

from . import chart, stocks
from .listing import Listed, ListingSource, Market, find
from .providers.base import (
    OPEN_PHASES, DailyFeed, NotConnected, ProviderError, QuoteFeed, RankingFeed, RateLimited, Ref, StockInfoFeed,
    Unsupported,
)
from .providers.config import DATA_DIR
from .providers.registry import Registry

log = logging.getLogger(__name__)

SORTS = ("amount", "volume", "gainers", "losers", "cap")
TZ = {"kr": ZoneInfo("Asia/Seoul"), "us": ZoneInfo("America/New_York")}
ROWS = 20
TTL_S = 30.0  # 장 상태를 모를 때 (D98)
OPEN_TTL_S = 10.0  # 장 열림 (D121)
CAP_TTL_S = 30.0  # 시가총액 탭 장 열림: 행마다 일봉 호출이라 짧게 못 줄임 (D121)
CAP_CANDIDATES = 100
CAP_DAYS = 10  # 시가총액 탭 행마다 최근 일봉(전날 종가·오늘 거래량)
PREVIEW_MONTHS = 3
PREV_WAIT_S = 3.0  # 표 요청이 전날 종가 받기를 기다리는 최대 시간 (D134)
PREV_RETRY_S = 60.0  # 전날 종가 받기 실패 뒤 다시 안 부름(429는 Retry-After만큼)

_now: Callable[[], float] = time.monotonic  # 테스트가 바꿔 끼운다


@dataclass
class _Entry:
    at: float
    data: dict[str, Any]
    ttl: float = TTL_S


Key = tuple[str, str, str, str]  # (출처, 키 주인, 시장, 정렬)
_CACHE: dict[Key, _Entry] = {}
_LOCKS: dict[Key, threading.Lock] = {}
_GUARD = threading.Lock()
_MASTERS: dict[tuple[str, str, str], dict[str, Any]] = {}  # 파일을 안 쓰는 모드(가짜)의 후보 목록


PrevKey = tuple[str, str, str, date, str]  # (출처, 키 주인, 시장, 오늘, 코드)
_PREV: dict[PrevKey, Decimal | None] = {}  # 전날 정규장 종가, 그날 메모리 (D134). None = 전날 봉 없음
_PREV_FAIL: dict[PrevKey, float] = {}  # 실패 뒤 다시 부를 수 있는 시각(_now)
_PREV_TODO: dict[tuple[str, str, str], list[tuple[date, str]]] = {}  # (출처, 키 주인, 시장) → 받을 것
_PREV_RUN: set[tuple[str, str, str]] = set()
_PREV_COND = threading.Condition()


def clear_cache() -> None:
    with _GUARD:
        _CACHE.clear()
        _LOCKS.clear()
        _MASTERS.clear()
    with _PREV_COND:
        _PREV.clear()
        _PREV_FAIL.clear()
        _PREV_TODO.clear()


def _lock(key: Key) -> threading.Lock:
    with _GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


# ---- 거르기·정렬 (순수) -----------------------------------------------------------

SKIP_KINDS = ("etf", "etn")


def keep(market: str, listed: Listed | None, volume: int | float | Decimal | None, kind: str | None = None) -> bool:
    """D94 거르기 4개."""
    if listed is None or kind in SKIP_KINDS:  # ① 목록에 없음, ETF·ETN
        return False
    if market == "kr" and listed["code"][5] != "0":  # ② 국내 우선주
        return False
    if market == "kr" and "스팩" in listed["name"]:  # ③ 국내 스팩
        return False
    return volume != 0  # ④ 거래량 0(거래정지)


def cap_order(items: Iterable[tuple[str, Any, Any]]) -> list[tuple[str, Any, Any]]:
    """(코드, 상장주식수, 가격) → 시가총액 큰 순, 같으면 코드. 상장주식수로 줄 세우는 유일한 곳 (D100)."""
    return sorted(items, key=lambda it: (-(Decimal(str(it[1])) * Decimal(str(it[2]))), it[0]))


def _row(market: str, listed: Listed, price: Decimal, change_pct: Decimal | None, volume: int | None,
         amount: Decimal | None, shares: int | float | None, amount_currency: str | None = None) -> dict[str, Any]:
    dec = stocks.DECIMALS[market]
    amount_krw = (amount_currency or stocks.CURRENCY[market]) == "KRW"
    p = chart.round_price(dec, price)
    return {
        "rank": 0,
        "code": listed["code"],
        "name": listed["name"],
        "exchange": listed["exchange"],
        "price": p,
        "change_pct": None if change_pct is None else chart.round_price(2, change_pct),
        "volume": None if volume is None else int(volume),
        "amount": None if amount is None else (int(amount) if amount_krw else chart.round_price(2, amount)),
        "market_cap": None if shares is None else int(shares * p),
    }


def _top(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = rows[:ROWS]
    for i, r in enumerate(out):
        r["rank"] = i + 1
    return out


def _shell(state: str, market: str, sort: str) -> dict[str, Any]:
    return {"state": state, "market": market, "sort": sort, "as_of": None, "stale": False, "pending": False,
            "currency": stocks.CURRENCY[market], "amount_currency": stocks.CURRENCY[market],
            "decimals": stocks.DECIMALS[market], "session": None, "rows": []}


def _pct(last: Decimal, base: Decimal | None, rate: Decimal | None) -> Decimal | None:
    if rate is not None:
        return rate * 100
    if base:
        return (last - base) / base * 100
    return None


def _as_of(t: datetime | None, market: str) -> str | None:
    """기준 시각을 그 시장 현지 시각 ISO로 (예: 2026-12-04T15:30:00+09:00)."""
    return None if t is None else t.astimezone(TZ[market]).isoformat()


# ---- 정렬 4개 (순위 기능) -------------------------------------------------------------

def _shares_map(registry: Registry, src: str, listing: ListingSource, market: str) -> Callable[[str], int | None]:
    if market == "kr":
        return lambda code: listing.shares_of("kr", code)
    master = _read_master(registry, src, market)
    shares = master.get("shares", {}) if master else {}
    return lambda code: shares.get(code)


def _ranked(registry: Registry, src: str, feed: RankingFeed, listing: ListingSource, market: str,
            sort: str) -> dict[str, Any]:
    result = feed.ranking(market, sort)  # type: ignore[arg-type]
    by_code = {r["code"]: r for r in listing.rows(market)}  # type: ignore[arg-type]
    shares_of = _shares_map(registry, src, listing, market)
    amount_currency = result.amount_currency or result.currency or stocks.CURRENCY[market]
    rows = []
    for it in sorted(result.rows, key=lambda i: i.rank):
        listed = by_code.get(it.ref.code)
        if not keep(market, listed, it.volume, listing.kind_of(market, it.ref.code)):  # type: ignore[arg-type]
            continue
        rows.append(_row(market, listed, it.last, _pct(it.last, it.base, it.change), it.volume, it.amount,  # type: ignore[arg-type]
                         shares_of(listed["code"]), amount_currency))  # type: ignore[index]
    return {**_shell("ok", market, sort), "as_of": _as_of(result.as_of, market), "amount_currency": amount_currency,
            "rows": _top(rows)}


# ---- 시가총액 탭 (계산, D95) ----------------------------------------------------------

def _master_path(src: str, market: str) -> Path:
    return DATA_DIR / src / f"master_{market}.json"


def _read_master(registry: Registry, src: str, market: str) -> dict[str, Any] | None:
    if not registry.writes_files:
        return _MASTERS.get((src, registry.owner(src), market))
    try:
        return json.loads(_master_path(src, market).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _today(registry: Registry, market: str) -> date:
    return registry.now().astimezone(TZ[market]).date()


def _master(registry: Registry, src: str, listing: ListingSource, market: str) -> dict[str, Any]:
    """시가총액 후보(하루 1번, D95): 거른 전체에 현재가 → 상장주식수 × 현재가 상위 100. 미국은 상장주식수도 여기서."""
    today = _today(registry, market).isoformat()
    cached = _read_master(registry, src, market)
    if cached and cached.get("date") == today:
        return cached
    rows = [r for r in listing.rows(market) if keep(market, r, None, listing.kind_of(market, r["code"]))]  # type: ignore[arg-type]
    codes = [r["code"] for r in rows]
    shares: dict[str, int] = {}
    if market == "kr":
        for c in codes:
            n = listing.shares_of("kr", c)
            if n:
                shares[c] = n
    else:
        info = registry.of(src, StockInfoFeed, market).info([Ref(market, c) for c in codes])  # type: ignore[arg-type]
        shares = {ref.code: i.shares for ref, i in info.items() if i.shares}
    got = registry.of(src, QuoteFeed, market).quotes([Ref(market, c) for c in codes if c in shares])  # type: ignore[arg-type]
    priced = [(ref.code, shares[ref.code], q.last) for ref, q in got.items() if ref.code in shares]
    top = [c for c, _, _ in cap_order(priced)[:CAP_CANDIDATES]]
    master = {"date": today, "top": top, "shares": shares if market == "us" else {}}
    if not registry.writes_files:  # 가짜 모드: 메모리만
        _MASTERS[(src, registry.owner(src), market)] = master
        return master
    path = _master_path(src, market)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return master


def _cap(registry: Registry, src: str, listing: ListingSource, market: str) -> dict[str, Any]:
    master = _master(registry, src, listing, market)
    by_code = {r["code"]: r for r in listing.rows(market)}  # type: ignore[arg-type]
    shares_of = _shares_map(registry, src, listing, market)
    got = registry.of(src, QuoteFeed, market).quotes([Ref(market, c) for c in master["top"]])  # type: ignore[arg-type]
    items = []
    stamps = []
    for ref, q in got.items():
        n = shares_of(ref.code)
        if n:
            items.append((ref.code, n, q.last))
            if q.at:
                stamps.append(q.at)
    amounts = {}
    amount_currency = stocks.CURRENCY[market]
    entry = _CACHE.get((src, registry.owner(src), market, "amount"))
    if entry:
        amounts = {r["code"]: r["amount"] for r in entry.data["rows"]}
        amount_currency = entry.data.get("amount_currency") or amount_currency
    daily = registry.of(src, DailyFeed, market)
    since = _today(registry, market) - timedelta(days=CAP_DAYS)
    rows = []
    for code, sh, last in cap_order(items):
        if len(rows) == ROWS:
            break
        listed = by_code.get(code)
        if not keep(market, listed, None, listing.kind_of(market, code)):  # type: ignore[arg-type]
            continue
        try:
            bars = daily.daily(Ref(market, code), since)  # type: ignore[arg-type]
        except ProviderError as e:  # 그 종목만 빠진다 (부분 결과)
            log.info("board cap bars unavailable %s/%s: %s", market, code, e)
            continue
        prev = bars[-2].close if len(bars) >= 2 else None
        volume = bars[-1].volume if bars else None
        if not keep(market, listed, volume):
            continue
        amount = amounts.get(code)
        rows.append(_row(market, listed, last, _pct(last, prev, None), volume,  # type: ignore[arg-type]
                         None if amount is None else Decimal(str(amount)), sh, amount_currency))
    return {**_shell("ok", market, sort="cap"), "as_of": _as_of(max(stamps) if stamps else None, market),
            "amount_currency": amount_currency, "rows": _top(rows)}


# ---- 전날 정규장 종가 (D134) ---------------------------------------------------------

def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="board-prev", daemon=True).start()


def _prev_worker(registry: Registry, src: str, market: str, wkey: tuple[str, str, str]) -> None:
    """받을 것을 하나씩 순서대로(일봉 그룹 한도, D119). 다 받으면 끝."""
    while True:
        with _PREV_COND:
            todo = _PREV_TODO.get(wkey)
            if not todo:
                _PREV_RUN.discard(wkey)
                _PREV_COND.notify_all()
                return
            day, code = todo.pop(0)
        key = (*wkey, day, code)
        try:
            close = stocks.prev_close(registry, src, Ref(market, code), day)  # type: ignore[arg-type]
        except Exception as e:  # ProviderError 포함: 그 행만 null, 잠시 뒤 다시
            hold = min(e.retry_after, PREV_RETRY_S) if isinstance(e, RateLimited) else PREV_RETRY_S
            log.info("board prev close unavailable %s/%s: %s", market, code, e)
            with _PREV_COND:
                _PREV_FAIL[key] = _now() + hold
                _PREV_COND.notify_all()
            continue
        with _PREV_COND:
            _PREV[key] = close
            _PREV_FAIL.pop(key, None)
            _PREV_COND.notify_all()


def _prevs(registry: Registry, src: str, market: str, codes: list[str], day: date,
           wait: float = PREV_WAIT_S) -> dict[str, Decimal | None]:
    """codes의 전날 정규장 종가(받은 것만). 없는 코드만 배경에서 1번씩, 이미 있으면 외부 호출 0. wait초까지 기다린다."""
    wkey = (src, registry.owner(src), market)

    def waiting(key: PrevKey) -> bool:
        failed = _PREV_FAIL.get(key)
        return key not in _PREV and (failed is None or failed <= _now())

    start = False
    with _PREV_COND:
        for old in [k for k in _PREV if k[3] != day]:  # 지난 날 값은 버린다
            del _PREV[old]
        for old in [k for k in _PREV_FAIL if k[3] != day]:
            del _PREV_FAIL[old]
        todo = _PREV_TODO.setdefault(wkey, [])
        for code in codes:
            if waiting((*wkey, day, code)) and (day, code) not in todo:
                todo.append((day, code))
        if todo and wkey not in _PREV_RUN:
            _PREV_RUN.add(wkey)
            start = True
    if start:
        _spawn(lambda: _prev_worker(registry, src, market, wkey))
    deadline = time.monotonic() + wait
    with _PREV_COND:
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not any(waiting((*wkey, day, c)) for c in codes):
                break
            _PREV_COND.wait(left)
        return {c: _PREV[(*wkey, day, c)] for c in codes if (*wkey, day, c) in _PREV}


def _rebase(registry: Registry, src: str, market: str, data: dict[str, Any]) -> dict[str, Any]:
    """행 등락률 = 전날 정규장 종가 대비(상세 머리와 같은 식 chart.diff). 못 받은 행 null + pending. 순서 그대로."""
    if data["state"] != "ok" or not data["rows"]:
        return data
    day = stocks.today_of(registry, market, stocks.session(registry, src, market))
    prevs = _prevs(registry, src, market, [r["code"] for r in data["rows"]], day)
    dec = stocks.DECIMALS[market]
    rows = []
    for r in data["rows"]:
        p = prevs.get(r["code"])
        pct = None if p is None else chart.diff(dec, chart.round_price(dec, p), r["price"])[1]
        rows.append({**r, "change_pct": pct})
    return {**data, "rows": rows, "pending": any(r["code"] not in prevs for r in data["rows"])}


def _out(registry: Registry, src: str, market: str, data: dict[str, Any]) -> dict[str, Any]:
    return {**_rebase(registry, src, market, data), "session": stocks.session_json(registry, src, market)}


# ---- 화면 하나 -------------------------------------------------------------------

def ttl_for(registry: Registry, src: str, market: str, sort: str) -> float:
    """D121: 장 열림 10초(시가총액 30초), 닫힘 = 다음 상태 바뀔 때까지(최대 1시간), 장 상태 모름 30초.
    프론트가 장 밖에 잘못 불러도 외부 호출이 늘지 않게(D120 두 번째 자리)."""
    s = stocks.session(registry, src, market)
    if s is None:
        return TTL_S
    if s.phase in OPEN_PHASES:
        return CAP_TTL_S if sort == "cap" else OPEN_TTL_S
    return stocks.until(registry, s.next_change)


def view(listing: ListingSource, registry: Registry, market: Market, sort: str) -> dict[str, Any]:
    """GET /api/board. 늘 dict (state ok·not_connected·unavailable). 순위를 주는 곳이 없거나(fdr) 키가 없으면
    not_connected(외부 호출 0). 표 한 장의 값은 순위를 준 출처 하나에서만(D111)."""
    try:
        src, feed = registry.get(RankingFeed, market)
    except (NotConnected, Unsupported):
        return _shell("not_connected", market, sort)
    key = (src, registry.owner(src), market, sort)
    with _lock(key):
        entry = _CACHE.get(key)
        if entry and _now() - entry.at < entry.ttl:
            return _out(registry, src, market, entry.data)
        try:
            if sort == "cap":
                data = _cap(registry, src, listing, market)
            else:
                data = _ranked(registry, src, feed, listing, market, sort)
        except Exception as e:  # ProviderError·목록 없음 등 → 직전 값 또는 unavailable
            log.info("board unavailable %s/%s: %s", market, sort, e)
            if entry:
                return _out(registry, src, market, {**entry.data, "stale": True})
            return _shell("unavailable", market, sort)
        _CACHE[key] = _Entry(_now(), data, ttl_for(registry, src, market, sort))
        return _out(registry, src, market, data)


def _cached_rows(market: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """지금 표 캐시의 (표, 행). 거래대금 탭이 먼저."""
    with _GUARD:
        entries = sorted(((k, e) for k, e in _CACHE.items() if k[2] == market), key=lambda ke: ke[0][3] != "amount")
    return [(e.data, r) for _, e in entries for r in e.data["rows"]]


def preview(listing: ListingSource, registry: Registry, market: Market, code: str) -> dict[str, Any] | None:
    """미리보기 (D101·D123): 부를 때마다 지금 표 캐시 행에 있는 코드만(아니면 None, 외부 호출 0).
    값은 상세 머리와 같은 함수·캐시: 지금 가격 패널(live), 일봉(파일 캐시 + 오늘 봉), 52주(chart.w52), 발행주식수(그날 캐시),
    거래대금(D102 표 캐시). 봉 = 마지막 봉 − 3개월."""
    if not any(r["code"] == code for _, r in _cached_rows(market)):
        return None
    listed = find(listing, market, code)
    if listed is None:
        return None
    daily = stocks.daily(registry, listed, with_today=True)
    if not daily:
        return None
    live = stocks.live(registry, stocks.ref(listed))
    bar = (live.get("data") or {}).get("bar") if live["state"] == "ok" else None
    start = chart.range_start(daily[-1][0], PREVIEW_MONTHS)
    return {"code": code, "name": listed["name"], "decimals": stocks.DECIMALS[market], "currency": stocks.CURRENCY[market],
            "bars": [[b[0], b[1], b[2], b[3], b[4]] for b in daily if b[0] >= start],
            "w52": chart.w52(daily),
            "shares": stocks.shares_of(listing, registry, listed),
            "amount": amount_for(market, code, bar["date"] if bar else daily[-1][0]),
            "live": live}


def local_date(as_of: str | None, market: str) -> str | None:
    if not as_of:
        return None
    try:
        t = datetime.fromisoformat(as_of[:-1] + "+00:00" if as_of.endswith("Z") else as_of)  # 3.10은 Z를 못 읽음
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(TZ[market]).date().isoformat()


def amount_for(market: str, code: str, last_date: str) -> dict[str, Any] | None:
    """상세 머리 거래대금 (D102): 표 캐시에 이 종목 행이 있고 기준 시각의 현지 날짜 = 마지막 봉 날짜일 때만. 외부 호출 0."""
    for data, r in _cached_rows(market):
        if r["code"] == code and r.get("amount") is not None and local_date(data.get("as_of"), market) == last_date:
            return {"value": r["amount"], "date": last_date}
    return None
