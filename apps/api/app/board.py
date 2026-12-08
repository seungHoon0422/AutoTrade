"""종목 메인 표 (S10b, D93~D101): 정렬 탭 5개(거래대금·거래량·상승률·하락률·시가총액), 행 20, 기준 시각.

- 출처: 토스 순위(D94). 시가총액 탭은 토스에 순위가 없어 계산(D95). 이름·거래소는 목록(D67), 국내 상장주식수는 D84.
- 거르기(D94): ① 목록에 없는 코드(ETF·ETN·KONEX 등) ② 국내 우선주(코드 6번째 글자 ≠ 0) ③ 국내 이름에 "스팩" ④ 거래량 0
  → 앞 20행, 순위 다시 1~20. 우리가 고르는 기준(유의 종목 빼기 등)은 만들지 않는다(D93).
- 캐시(D98): 메모리만, 키 (client_id, market, sort), 30초, 같은 키 동시 요청은 한 번. 실패하면 직전 값 + stale, 없으면 unavailable.
  키가 없으면 not_connected(외부 호출 0). 시세 원본을 파일에 쌓지 않는다(D92 본인용). 시가총액 후보 목록만 하루 1번 파일.
- 가짜 모드(D99): fixtures/fake_stocks.json "board" — 정렬 5개를 여기서 계산한다(QA가 같은 계산으로 대조).
  정렬: 값 큰 순(하락률은 작은 순), 같으면 코드 오름차순. 상승률 탭은 오른 종목만, 하락률 탭은 내린 종목만.
- 상장주식수로 줄 세우는 곳은 cap_order() 한 함수뿐(D100). 표시용이라 판단에 안 들어간다(D72·D90). 읽기만.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

from . import chart, stocks, toss
from .listing import Listed, ListingSource, Market, find
from .prices import STOCKS_FIXTURE_PATH, QuoteSource

log = logging.getLogger(__name__)

SORTS = ("amount", "volume", "gainers", "losers", "cap")
KIND = {"amount": "MARKET_TRADING_AMOUNT", "volume": "MARKET_TRADING_VOLUME", "gainers": "TOP_GAINERS", "losers": "TOP_LOSERS"}
COUNTRY = {"kr": "KR", "us": "US"}
TZ = {"kr": ZoneInfo("Asia/Seoul"), "us": ZoneInfo("America/New_York")}
ROWS = 20
TTL_S = 30.0
CAP_CANDIDATES = 100
PREVIEW_MONTHS = 3
FAKE_CLIENT = "fake"

_now: Callable[[], float] = time.monotonic  # 테스트가 바꿔 끼운다


@dataclass
class _Entry:
    at: float
    data: dict[str, Any]


_CACHE: dict[tuple[str, str, str], _Entry] = {}
_LOCKS: dict[tuple[str, str, str], threading.Lock] = {}
_GUARD = threading.Lock()


def clear_cache() -> None:
    with _GUARD:
        _CACHE.clear()
        _LOCKS.clear()


def _lock(key: tuple[str, str, str]) -> threading.Lock:
    with _GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def _round(value: float, decimals: int) -> int | float:
    d = Decimal(str(value)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    return int(d) if decimals == 0 else float(d)


def _code(market: str, symbol: str) -> str:
    """토스 심볼 → 우리 코드. 미국 `BRK.B` → `BRK-B` (D67 형식)."""
    s = symbol.strip().upper()
    return s.replace(".", "-") if market == "us" else s


def _symbol(market: str, code: str) -> str:
    return code.replace("-", ".") if market == "us" else code


# ---- 거르기·정렬 (순수) -----------------------------------------------------------

def keep(market: str, listed: Listed | None, volume: float | None) -> bool:
    """D94 거르기 4개."""
    if listed is None:  # ① 목록에 없음
        return False
    if market == "kr" and listed["code"][5] != "0":  # ② 국내 우선주
        return False
    if market == "kr" and "스팩" in listed["name"]:  # ③ 국내 스팩
        return False
    return volume != 0  # ④ 거래량 0(거래정지)


def cap_order(items: Iterable[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    """(코드, 상장주식수, 가격) → 시가총액 큰 순, 같으면 코드. 상장주식수로 줄 세우는 유일한 곳 (D100)."""
    return sorted(items, key=lambda it: (-(it[1] * it[2]), it[0]))


def _row(market: str, listed: Listed, price: float, change_pct: float | None, volume: float | None,
         amount: float | None, shares: float | None) -> dict[str, Any]:
    dec = stocks.DECIMALS[market]
    p = _round(price, dec)
    return {
        "rank": 0,
        "code": listed["code"],
        "name": listed["name"],
        "exchange": listed["exchange"],
        "price": p,
        "change_pct": None if change_pct is None else _round(change_pct, 2),
        "volume": None if volume is None else int(volume),
        "amount": None if amount is None else (int(amount) if market == "kr" else _round(amount, 2)),
        "market_cap": None if shares is None else int(shares * p),
    }


def _top(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = rows[:ROWS]
    for i, r in enumerate(out):
        r["rank"] = i + 1
    return out


def _shell(state: str, market: str, sort: str) -> dict[str, Any]:
    return {"state": state, "market": market, "sort": sort, "as_of": None, "stale": False,
            "currency": stocks.CURRENCY[market], "decimals": stocks.DECIMALS[market], "rows": []}


def _pct(last: float, base: float | None, rate: float | None) -> float | None:
    if rate is not None:
        return rate * 100
    if base:
        return (last - base) / base * 100
    return None


# ---- 가짜 모드 (D99) ------------------------------------------------------------

def _fake(listing: ListingSource, market: str, sort: str, fixture: Path = STOCKS_FIXTURE_PATH) -> dict[str, Any] | None:
    data = json.loads(fixture.read_text(encoding="utf-8"))
    board = data.get("board", {})
    if market not in board:
        return None  # 실패 경로 (unavailable)
    by_code = {r["code"]: r for r in listing.rows(market)}  # type: ignore[arg-type]
    src = []
    for r in board[market]:
        pct = (r["last"] - r["base"]) / r["base"] * 100
        src.append((r, float(_round(pct, 2))))
    if sort == "amount":
        src.sort(key=lambda x: (-x[0]["amount"], x[0]["code"]))
    elif sort == "volume":
        src.sort(key=lambda x: (-x[0]["volume"], x[0]["code"]))
    elif sort == "gainers":
        src = sorted((x for x in src if x[1] > 0), key=lambda x: (-x[1], x[0]["code"]))
    elif sort == "losers":
        src = sorted((x for x in src if x[1] < 0), key=lambda x: (x[1], x[0]["code"]))
    rows = []
    if sort == "cap":
        priced = {r["code"]: (r, pct) for r, pct in src}
        items = [(code, float(listing.shares_of(market, code) or 0), float(priced[code][0]["last"]))  # type: ignore[arg-type]
                 for code in priced if listing.shares_of(market, code)]  # type: ignore[arg-type]
        for code, sh, _ in cap_order(items):
            r, pct = priced[code]
            if keep(market, by_code.get(code), r["volume"]):
                rows.append(_row(market, by_code[code], r["last"], pct, r["volume"], r["amount"], sh))
    else:
        for r, pct in src:
            listed = by_code.get(r["code"])
            if keep(market, listed, r["volume"]):
                shares = listing.shares_of(market, r["code"])  # type: ignore[arg-type]
                rows.append(_row(market, listed, r["last"], pct, r["volume"], r["amount"], shares))  # type: ignore[arg-type]
    return {**_shell("ok", market, sort), "as_of": board.get("as_of"), "rows": _top(rows)}


# ---- 실제 (토스) -----------------------------------------------------------------

def _shares_map(client: toss.TossClient, listing: ListingSource, market: str) -> Callable[[str], float | None]:
    if market == "kr":
        return lambda code: listing.shares_of("kr", code)  # type: ignore[return-value]
    master = _read_master(client, market)
    shares = master.get("shares", {}) if master else {}
    return lambda code: shares.get(code)


def _ranked(client: toss.TossClient, listing: ListingSource, market: str, sort: str) -> dict[str, Any]:
    result = client.rankings(COUNTRY[market], KIND[sort], 100)  # type: ignore[arg-type]
    by_code = {r["code"]: r for r in listing.rows(market)}  # type: ignore[arg-type]
    shares_of = _shares_map(client, listing, market)
    rows = []
    for it in sorted(result.items, key=lambda i: i.rank):
        listed = by_code.get(_code(market, it.symbol))
        if not keep(market, listed, it.volume):
            continue
        rows.append(_row(market, listed, it.last, _pct(it.last, it.base, it.change_rate), it.volume, it.amount,  # type: ignore[arg-type]
                         shares_of(listed["code"])))  # type: ignore[index]
    return {**_shell("ok", market, sort), "as_of": result.ranked_at, "rows": _top(rows)}


def _master_path(client: toss.TossClient, market: str) -> Path:
    return client.data_dir / f"master_{market}.json"


def _read_master(client: toss.TossClient, market: str) -> dict[str, Any] | None:
    try:
        return json.loads(_master_path(client, market).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _today(market: str) -> str:
    return datetime.now(TZ[market]).date().isoformat()


def _master(client: toss.TossClient, listing: ListingSource, market: str) -> dict[str, Any]:
    """시가총액 후보(하루 1번, D95): 거른 전체에 /prices → 상장주식수 × 현재가 상위 100. 미국은 상장주식수도 여기서."""
    cached = _read_master(client, market)
    if cached and cached.get("date") == _today(market):
        return cached
    rows = [r for r in listing.rows(market) if keep(market, r, None)]  # type: ignore[arg-type]
    codes = [r["code"] for r in rows]
    shares: dict[str, float] = {}
    if market == "kr":
        for c in codes:
            n = listing.shares_of("kr", c)
            if n:
                shares[c] = float(n)
    else:
        for i in range(0, len(codes), toss.BATCH):
            got = client.stocks([_symbol(market, c) for c in codes[i:i + toss.BATCH]])
            shares.update({_code(market, s): n for s, n in got.items()})
    priced: list[tuple[str, float, float]] = []
    with_shares = [c for c in codes if c in shares]
    for i in range(0, len(with_shares), toss.BATCH):
        got = client.prices([_symbol(market, c) for c in with_shares[i:i + toss.BATCH]])
        priced += [(_code(market, s), shares[_code(market, s)], p.last) for s, p in got.items() if _code(market, s) in shares]
    top = [c for c, _, _ in cap_order(priced)[:CAP_CANDIDATES]]
    master = {"date": _today(market), "top": top, "shares": shares if market == "us" else {}}
    path = _master_path(client, market)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return master


def _cap(client: toss.TossClient, listing: ListingSource, market: str) -> dict[str, Any]:
    master = _master(client, listing, market)
    by_code = {r["code"]: r for r in listing.rows(market)}  # type: ignore[arg-type]
    shares_of = _shares_map(client, listing, market)
    got = client.prices([_symbol(market, c) for c in master["top"]])
    items = []
    stamps = []
    for s, p in got.items():
        code = _code(market, s)
        n = shares_of(code)
        if n:
            items.append((code, float(n), p.last))
            if p.timestamp:
                stamps.append(p.timestamp)
    amounts = {}
    entry = _CACHE.get((client.client_id, market, "amount"))
    if entry:
        amounts = {r["code"]: r["amount"] for r in entry.data["rows"]}
    rows = []
    for code, sh, last in cap_order(items):
        if len(rows) == ROWS:
            break
        bars = client.candles_1d(_symbol(market, code), 2)
        prev = bars[-2][4] if len(bars) >= 2 else None
        volume = bars[-1][5] if bars else None
        if not keep(market, by_code.get(code), volume):
            continue
        rows.append(_row(market, by_code[code], last, _pct(last, prev, None), volume, amounts.get(code), sh))
    return {**_shell("ok", market, sort="cap"), "as_of": max(stamps) if stamps else None, "rows": _top(rows)}


# ---- 화면 하나 -------------------------------------------------------------------

def view(listing: ListingSource, market: Market, sort: str) -> dict[str, Any]:
    """GET /api/board. 늘 dict (state ok·not_connected·unavailable)."""
    fake = os.environ.get("AUTOTRADE_PRICES") == "fake"
    client = None if fake else toss.toss_client()
    if not fake and client is None:
        return _shell("not_connected", market, sort)
    key = (FAKE_CLIENT if fake else client.client_id, market, sort)  # type: ignore[union-attr]
    with _lock(key):
        entry = _CACHE.get(key)
        if entry and _now() - entry.at < TTL_S:
            return entry.data
        try:
            if fake:
                data = _fake(listing, market, sort)
                if data is None:
                    raise toss.TossError("fake: no board")
            elif sort == "cap":
                data = _cap(client, listing, market)  # type: ignore[arg-type]
            else:
                data = _ranked(client, listing, market, sort)  # type: ignore[arg-type]
        except Exception as e:  # TossError·목록 없음 등 → 직전 값 또는 unavailable
            log.info("board unavailable %s/%s: %s", market, sort, e)
            if entry:
                return {**entry.data, "stale": True}
            return _shell("unavailable", market, sort)
        _CACHE[key] = _Entry(_now(), data)
        return data


def _cached_rows(market: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """지금 표 캐시의 (표, 행). 거래대금 탭이 먼저."""
    with _GUARD:
        entries = sorted(((k, e) for k, e in _CACHE.items() if k[1] == market), key=lambda ke: ke[0][2] != "amount")
    return [(e.data, r) for _, e in entries for r in e.data["rows"]]


def preview(listing: ListingSource, quotes: QuoteSource, market: Market, code: str) -> dict[str, Any] | None:
    """미리보기 (D101): 지금 표 캐시 행에 있는 코드만(아니면 None, 외부 호출 0). 표시용 시세(D79) 마지막 봉 − 3개월."""
    if not any(r["code"] == code for _, r in _cached_rows(market)):
        return None
    listed = find(listing, market, code)
    if listed is None:
        return None
    daily = quotes.daily(stocks.instrument(listed))
    if not daily:
        return None
    start = chart.range_start(daily[-1][0], PREVIEW_MONTHS)
    return {"code": code, "name": listed["name"], "decimals": stocks.DECIMALS[market],
            "bars": [[b[0], b[1], b[2], b[3], b[4]] for b in daily if b[0] >= start]}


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
