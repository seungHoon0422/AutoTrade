"""섹터 (S12g, D126): 하루 1번 저장 + 역색인 + 상세 섹터 패널. 표시 전용(판단 코드는 모름, D90·D128).

- 저장: `data/{provider}/sectors_{market}.json`(형식 1, 원자적 쓰기) = 트리 + 섹터별 [코드, 이름, 시가총액, 통화] **응답 순서**.
  장중 거래량·거래대금은 버림(D98·D113). 가짜 모드(파일 안 씀)는 메모리.
- 언제: 그 시장 상세가 섹터 패널을 처음 부를 때 저장 날짜(KST) ≠ 오늘이면 배경 스레드 1개(시장당 동시 1번, 순차).
  그동안 전날 저장본 stale, 없으면 unavailable. 하나라도 실패하면 안 씀(전날 파일 유지), 10분 뒤 다시.
- 역색인: 종목의 섹터 = 그 종목을 담은 섹터 중 **자식 섹터에 그 종목이 없는 것**(가장 아래). 경로 = parent 따라 대 › 중 › 소.
- 같은 섹터 목록 = 저장 순서 앞 50행 + 지금 종목(밖이면 끝에). 순번·순위·요약·등락률·ETF 없음.
- 현재가: 목록 확인(D76)된 코드만 `/prices` 1회(최대 200), 장중 60초·장 밖 다음 상태 바뀔 때까지 메모리.
- 시가총액(D131): 상세 머리와 같은 식(`stocks.caps_now`: 종목 정보 그날 캐시 × 현재가, `/stocks` 일괄 1번), 통화 = 현재가 통화.
  저장한 섹터 시가총액은 회사 단위(국내 우선주 포함, 전날 종가)라 화면에 안 씀(순서에만).
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from . import chart, stocks
from .listing import ListingSource, Market
from .providers.base import OPEN_PHASES, NotConnected, ProviderError, QuoteFeed, SectorFeed, Unsupported
from .providers.cache import local_today
from .providers.config import DATA_DIR
from .providers.registry import Registry

log = logging.getLogger(__name__)

FORMAT = 1
RETRY_S = 600.0  # 저장 실패 뒤 다시 시도까지
PRICE_TTL_S = 60.0
LIST_ROWS = 50
PRICE_MAX = 200


@dataclass
class Saved:
    day: date
    tree: list[tuple[str, str, int, str | None]]  # (id, 이름, depth, parent) 응답 순서
    members: dict[str, list[tuple[str, str, Decimal | None, str | None]]]  # id → [(코드, 이름, 시가총액, 통화)]
    index: dict[str, list[str]] = field(default_factory=dict)  # 코드 → 가장 아래 섹터 id들

    def __post_init__(self) -> None:
        self.index = _index(self.tree, self.members)


@dataclass
class _State:
    saved: Saved | None = None
    loading: bool = False
    failed_at: float | None = None
    file_read: bool = False


_LOCK = threading.Lock()
_STATES: dict[tuple[str, str, str], _State] = {}
_PRICES: dict[tuple[Any, ...], tuple[float, Any]] = {}


def clear() -> None:
    """테스트용."""
    with _LOCK:
        _STATES.clear()
        _PRICES.clear()


def _index(tree: list[tuple[str, str, int, str | None]],
           members: dict[str, list[tuple[str, str, Decimal | None, str | None]]]) -> dict[str, list[str]]:
    sets = {sid: {m[0] for m in rows} for sid, rows in members.items()}
    children: dict[str, list[str]] = {}
    for sid, _, _, parent in tree:
        if parent is not None:
            children.setdefault(parent, []).append(sid)
    out: dict[str, list[str]] = {}
    for sid, _, _, _ in tree:  # 트리 순서(depth 오름차순, id 오름차순) 그대로
        for code in sets.get(sid, ()):
            if not any(code in sets.get(ch, ()) for ch in children.get(sid, ())):
                out.setdefault(code, []).append(sid)
    return out


def _path(src: str, market: str) -> Path:
    return DATA_DIR / src / f"sectors_{market}.json"


def _read(path: Path) -> Saved | None:
    try:
        raw = json.loads(path.read_text("utf-8"))
        if raw.get("format") != FORMAT:
            return None
        tree = [(str(i), str(n), int(d), None if p is None else str(p)) for i, n, d, p in raw["sectors"]]
        members = {sid: [(str(c), str(n), None if cap is None else Decimal(cap), cur) for c, n, cap, cur in rows]
                   for sid, rows in raw["members"].items()}
        return Saved(date.fromisoformat(raw["date"]), tree, members)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write(path: Path, saved: Saved) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"format": FORMAT, "date": saved.day.isoformat(), "sectors": [list(t) for t in saved.tree],
            "members": {sid: [[c, n, None if cap is None else str(cap), cur] for c, n, cap, cur in rows]
                        for sid, rows in saved.members.items()}}
    tmp = path.with_suffix(f".tmp{os.getpid()}.{threading.get_ident()}")
    tmp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _fetch(feed: Any, market: str, today: date) -> Saved:
    """`/sectors` 1 + 섹터 수 × `/sectors/{id}/stocks` 1, 순차. 하나라도 실패하면 예외(저장 안 함)."""
    tree = [(s.id, s.name, s.depth, s.parent) for s in feed.sectors()]
    members = {sid: [(m.code, m.name, m.market_cap, m.currency) for m in feed.members(sid, market)]
               for sid, _, _, _ in tree}
    return Saved(today, tree, members)


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="sectors-save", daemon=True).start()


def _ensure(registry: Registry, src: str, feed: Any, market: str) -> _State:
    """저장본 읽기 + 필요하면 저장 시작. 파일을 쓰는 구성은 배경 스레드, 가짜(메모리)는 바로."""
    key = (src, registry.owner(src), market)
    today = local_today("kr", registry.now())
    with _LOCK:
        st = _STATES.setdefault(key, _State())
        if not st.file_read and registry.writes_files:
            st.file_read = True
            st.saved = _read(_path(src, market))
        fresh = st.saved is not None and st.saved.day == today
        waited = st.failed_at is not None and time.monotonic() - st.failed_at < RETRY_S
        if fresh or st.loading or waited:
            return st
        st.loading = True

    def run() -> None:
        t0 = time.monotonic()
        try:
            saved = _fetch(feed, market, today)
            if registry.writes_files:
                _write(_path(src, market), saved)
        except (ProviderError, OSError) as e:
            log.info("sectors save failed %s/%s: %s", src, market, e)
            with _LOCK:
                st.loading, st.failed_at = False, time.monotonic()
            return
        log.info("sectors saved %s/%s: %d sectors in %.1fs", src, market, len(saved.tree), time.monotonic() - t0)
        with _LOCK:
            st.saved, st.loading, st.failed_at = saved, False, None

    if registry.writes_files:
        _spawn(run)
    else:
        run()
    return st


def _prices(registry: Registry, src: str, by_code: dict[str, Any], market: Market,
            codes: list[str]) -> tuple[dict[str, Any], str | None, str | None]:
    """목록 확인 코드만 현재가 1회 ({코드: Quote}, 기준 시각, 통화). 장중 60초 메모리."""
    listed = [by_code[c] for c in codes if c in by_code][:PRICE_MAX]
    key = ("prices", src, registry.owner(src), market, tuple(sorted(x["code"] for x in listed)))
    hit = _PRICES.get(key)
    if hit is not None and time.monotonic() < hit[0]:
        return hit[1]
    try:
        feed = registry.of(src, QuoteFeed, market)
        got = feed.quotes([stocks.ref(x) for x in listed])
    except ProviderError as e:
        log.info("sector prices unavailable %s: %s", market, e)
        return ({}, None, None) if hit is None else hit[1]
    quotes = {r.code: q for r, q in got.items()}
    at = max((q.at for q in quotes.values() if q.at is not None), default=None)
    currency = next((q.currency for q in quotes.values() if q.currency), None)
    sess = stocks.session(registry, src, market)
    ttl = PRICE_TTL_S if sess is None or sess.phase in OPEN_PHASES else stocks.until(registry, sess.next_change)
    value = (quotes, stocks._iso(at), currency)
    _PRICES[key] = (time.monotonic() + ttl, value)
    return value


def panel(listing: ListingSource, registry: Registry, market: Market, code: str,
          with_prices: bool = False) -> dict[str, Any] | None:
    """섹터 패널 (D112 모양). data = {saved_on, groups:[{path, total, rows}], price_at, price_currency, decimals}.
    안 속하면 groups []. 섹터는 응답 이름·순서 그대로, 순번 없음."""
    listed = stocks.checked(listing, market, code)
    if listed is None:
        return None
    try:
        src, feed = registry.get(SectorFeed, market)
    except NotConnected:
        return stocks.panel("not_connected")
    except Unsupported:
        return stocks.panel("unsupported")
    st = _ensure(registry, src, feed, market)
    saved = st.saved
    if saved is None:
        return stocks.panel("unavailable", src)
    stale = saved.day != local_today("kr", registry.now())
    names = {sid: (name, parent) for sid, name, _, parent in saved.tree}
    groups = []
    for sid in saved.index.get(code, []):
        path, cur = [], sid
        while cur is not None and cur in names:
            path.append({"id": cur, "name": names[cur][0]})
            cur = names[cur][1]
        rows = saved.members.get(sid, [])
        shown = rows[:LIST_ROWS]
        if not any(r[0] == code for r in shown):
            shown = shown + [r for r in rows if r[0] == code]
        groups.append({"path": path[::-1], "total": len(rows),
                       "rows": [{"code": c, "name": n, "me": c == code} for c, n, _, _ in shown]})
    by_code = {x["code"]: x for x in listing.rows(market)} if groups else {}  # 목록 확인 (D76), 한 번만 훑음
    quotes: dict[str, Any] = {}
    caps: dict[str, int | None] = {}
    price_at = price_currency = None
    if with_prices and groups:
        codes = list(dict.fromkeys(r["code"] for g in groups for r in g["rows"]))
        quotes, price_at, price_currency = _prices(registry, src, by_code, market, codes)
        caps = stocks.caps_now(listing, registry, market, {c: q.last for c, q in quotes.items() if c in by_code})
    dec = stocks.DECIMALS[market]
    for g in groups:
        for r in g["rows"]:
            r["listed"] = r["code"] in by_code
            q = quotes.get(r["code"])
            r["price"] = None if q is None else chart.round_price(dec, q.last)
            r["market_cap"] = None if q is None else caps.get(r["code"])
            r["cap_currency"] = None if r["market_cap"] is None else (q.currency or price_currency)
    data = {"saved_on": saved.day.isoformat(), "groups": groups, "price_at": price_at,
            "price_currency": price_currency, "decimals": dec}
    return stocks.panel("ok", src, price_at, stale, data)
