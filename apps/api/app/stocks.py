"""종목 화면 조립 (S7a·S7b·S9a·S10c·S11, D70·D75·D76·D81·D84·D102·D111): 형식 → 목록 확인 → Ref → 경로표의 일봉 → chart.py
→ 시가총액 → 거래대금(표 캐시를 읽기만) → 관계 줄. 읽기만.

S11 부가 패널(D112 모양 {state, source, as_of, stale, data}): 지금 가격(live, S11a·S11c), 종목 정보(info, S11b),
투자자별 매매(investors, S11g), 1일 차트(분봉, S11d). 패널마다 출처 하나(경로표의 첫 연결 공급자, D111).
캐시는 메모리만(D113): 현재가·오늘 봉 장중 10초·장 밖 다음 상태 바뀔 때까지, 장 운영 다음 바뀔 때까지,
종목 정보·상하한가 그날, 지정 사항 5분, 투자자별 매매 1시간.

서버는 사실(값, 날짜, 순번)만 준다. 문구는 프론트. 표시용 시세는 판단에 들어가지 않는다 (D72).
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from datetime import date, datetime, time as dtime, timedelta
from decimal import Decimal
from typing import Any, Callable
from zoneinfo import ZoneInfo

from . import backtest, board, chart, guardrails, runs
from .listing import CODE_RE, Listed, ListingSource, Market, find
from .providers.base import (
    OPEN_PHASES, FxFeed, InvestorFlowFeed, LimitsFeed, MinuteFeed, NotConnected, Ohlcv, ProviderError, QuoteFeed, Ref,
    Session, SessionFeed, StockInfoFeed, Unavailable, Unsupported,
)
from .providers.cache import local_today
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


def daily(registry: Registry, listed: Listed, with_today: bool = False) -> list[chart.Candle]:
    """표시용 일봉(경로표의 출처, 완성 봉 + with_today면 오늘 진행 중 봉) → 응답 직전 반올림 한 곳 (D80·D108)."""
    _, bars = registry.display_daily(ref(listed), with_today=with_today)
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
        bars = daily(registry, listed, with_today=True)
    except Exception as e:  # ProviderError 포함: 시세가 없으면 시세 실패 화면
        log.info("quotes unavailable %s/%s: %s", market, code, e)
        raise PricesUnavailable(listed) from None
    if not bars:
        raise PricesUnavailable(listed)
    numbers = with_minutes(registry, ref(listed), DECIMALS[market], bars, rng, interval)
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


# ---- S11 부가 패널 (D112) --------------------------------------------------------------

KST = ZoneInfo("Asia/Seoul")
LIVE_TTL_S = 10.0  # 장중 현재가·오늘 봉 (S11.arch 7절)
FX_TTL_S = 30.0  # 환율: 토스 1분 갱신
CLOSED_TTL_MAX_S = 3600.0  # 장 밖: 다음 상태 바뀔 때까지, 길어도 1시간
NOTICE_TTL_S = 300.0  # 지정 사항 5분
INVESTOR_TTL_S = 3600.0  # 투자자별 매매 1시간
INVESTOR_DAYS = 20
HIDDEN_NOTICES = ("VI_",)  # VI는 실시간이라 안 보임 (D116)
DEC_OF = {"kr": 0, "us": 2, "kr_index": 2, "us_index": 2, "fx": 2}

_GUARD = threading.Lock()
_MEM: dict[tuple[Any, ...], tuple[float, Any]] = {}  # (종류, 출처, 키 주인, …) → (만료 monotonic, 값)


def clear_cache() -> None:
    with _GUARD:
        _MEM.clear()


def _get(key: tuple[Any, ...]) -> Any:
    hit = _MEM.get(key)
    return hit[1] if hit is not None and time.monotonic() < hit[0] else None


def _put(key: tuple[Any, ...], value: Any, ttl: float) -> Any:
    _MEM[key] = (time.monotonic() + ttl, value)
    return value


def _last(key: tuple[Any, ...]) -> Any:
    """만료와 상관없이 직전 값 (stale 표시용)."""
    hit = _MEM.get(key)
    return None if hit is None else hit[1]


def panel(state: str, source: str | None = None, as_of: str | None = None, stale: bool = False,
          data: Any = None) -> dict[str, Any]:
    return {"state": state, "source": source, "as_of": as_of, "stale": stale, "data": data}


def _iso(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(KST).isoformat()


def _until(registry: Registry, t: datetime | None, cap: float = CLOSED_TTL_MAX_S) -> float:
    if t is None:
        return cap
    return max(1.0, min(cap, (t - registry.now()).total_seconds()))


def market_of(scope: str) -> str | None:
    """장 운영을 볼 시장: 국내 종목·지수 = kr, 미국 종목 = us, 환율·미국 지수 = 없음."""
    return {"kr": "kr", "kr_index": "kr", "us": "us"}.get(scope)


def session(registry: Registry, src: str, market: str) -> Session | None:
    """장 운영(같은 출처). 다음 상태 바뀔 때까지 메모리. 실패·안 줌 → 직전 값 또는 None."""
    key = ("session", src, registry.owner(src), market)
    got = _get(key)
    if got is not None:
        return got
    try:
        s = registry.of(src, SessionFeed, market).session(market, registry.now())  # type: ignore[arg-type]
    except ProviderError as e:
        log.info("session unavailable %s/%s: %s", src, market, e)
        return _last(key)
    return _put(key, s, _until(registry, s.next_change))


def session_json(registry: Registry, src: str, market: str) -> dict[str, Any] | None:
    s = session(registry, src, market)
    if s is None:
        return None
    return {"market": s.market, "day": s.day.isoformat(), "phase": s.phase, "next_change": _iso(s.next_change)}


def _bar_json(b: Ohlcv, dec: int, price: Decimal | None = None) -> dict[str, Any]:
    """오늘 봉. 종가 자리는 현재가(있으면), 고가·저가는 현재가까지 넓힌다(봉이 현재가와 같이 움직이게)."""
    close = b.close if price is None else price
    high, low = max(b.high, close), min(b.low, close)
    return {"date": b.t.isoformat(), "open": chart.round_price(dec, b.open), "high": chart.round_price(dec, high),
            "low": chart.round_price(dec, low), "close": chart.round_price(dec, close), "volume": b.volume}


def _quote_live(registry: Registry, src: str, r: Ref, sess: Session | None) -> tuple[dict[str, Any], str | None]:
    dec = DEC_OF[r.scope]
    q = registry.of(src, QuoteFeed, r.scope).quotes([r]).get(r)
    if q is None:
        raise Unavailable(f"{r.code}: no quote")
    today = sess.day if sess is not None else local_today(r.scope, registry.now())
    bars: list[Ohlcv] = []
    try:
        name, bars = registry.recent_daily(r)
        if name != src:  # 한 칸 = 한 출처 (D111)
            bars = []
    except ProviderError as e:
        log.info("recent bars unavailable %s: %s", r.code, e)
    prev = next((b for b in reversed(bars) if b.t < today), None)  # type: ignore[operator]
    bar = bars[-1] if bars and bars[-1].t >= today else None  # type: ignore[operator]
    price = chart.round_price(dec, q.last)
    change, pct = (None, None)
    if prev is not None:
        change, pct = chart.diff(dec, chart.round_price(dec, prev.close), price)
    phase = sess.phase if sess is not None else None
    data = {
        "price": price,
        "at": _iso(q.at),
        "prev": None if prev is None else {"date": prev.t.isoformat(), "close": chart.round_price(dec, prev.close)},
        "change": change,
        "change_pct": pct,
        "bar": None if bar is None else _bar_json(bar, dec, q.last),
        "in_progress": bar is not None and phase in OPEN_PHASES,
    }
    return data, _iso(q.at)


def _prev_business_day(sess: Session | None, today: date) -> date:
    if sess is not None and sess.prev_day is not None:
        return sess.prev_day
    d = today - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _fx_live(registry: Registry, src: str, r: Ref, sess_kr: Session | None) -> tuple[dict[str, Any], str | None]:
    """원/달러 매매기준율(S11e): 지금 값, 전날 대비 = 같은 API 전 영업일 15:30 KST 값."""
    fx = registry.of(src, FxFeed, "fx")
    now_rate = fx.rate(r.code)
    today = sess_kr.day if sess_kr is not None else registry.now().astimezone(KST).date()
    prev_day = _prev_business_day(sess_kr, today)
    pkey = ("fxprev", src, registry.owner(src), r.code, prev_day)
    prev = _get(pkey)
    if prev is None:
        try:
            prev = _put(pkey, fx.rate(r.code, datetime.combine(prev_day, dtime(15, 30), KST)), 86400)
        except ProviderError as e:
            log.info("fx prev unavailable: %s", e)
    price = chart.round_price(2, now_rate.mid)
    change, pct = (None, None)
    if prev is not None:
        change, pct = chart.diff(2, chart.round_price(2, prev.mid), price)
    data = {
        "price": price, "at": _iso(now_rate.at),
        "prev": None if prev is None else {"date": prev_day.isoformat(), "close": chart.round_price(2, prev.mid)},
        "change": change, "change_pct": pct, "bar": None, "in_progress": False,
    }
    return data, _iso(now_rate.at)


def live(registry: Registry, r: Ref) -> dict[str, Any]:
    """지금 가격 패널 (S11a·S11c·S11e). 실패하면 직전 값 + stale, 없으면 unavailable. 키 없음 = 외부 호출 0."""
    try:
        src, _ = registry.get(QuoteFeed, r.scope)
    except NotConnected:
        return panel("not_connected")
    except Unsupported:
        return panel("unsupported")
    key = ("live", src, registry.owner(src), r)
    got = _get(key)
    if got is not None:
        return got
    market = market_of(r.scope)
    try:
        if r.scope == "fx":
            sess = session(registry, src, "kr")
            data, as_of = _fx_live(registry, src, r, sess)
            ttl = FX_TTL_S
        else:
            sess = session(registry, src, market) if market else None
            data, as_of = _quote_live(registry, src, r, sess)
            ttl = LIVE_TTL_S if sess is None or sess.phase in OPEN_PHASES else _until(registry, sess.next_change)
    except ProviderError as e:
        log.info("live unavailable %s/%s: %s", r.scope, r.code, e)
        last = _last(key)
        if last is not None:
            return {**last, "stale": True}
        return panel("unavailable", src)
    data["session"] = None if market is None or r.scope == "fx" else session_json(registry, src, market)
    data["decimals"] = DEC_OF[r.scope]
    return _put(key, panel("ok", src, as_of, False, data), ttl)


def checked(listing: ListingSource, market: Market, code: str) -> Listed | None:
    """형식 → 목록 (D76). 목록에 있는 종목만 외부 호출 대상. ListingUnavailable."""
    if not CODE_RE[market].match(code):
        return None
    return find(listing, market, code)


def stock_live(listing: ListingSource, registry: Registry, market: Market, code: str) -> dict[str, Any] | None:
    listed = checked(listing, market, code)
    return None if listed is None else live(registry, ref(listed))


def info(listing: ListingSource, registry: Registry, market: Market, code: str) -> dict[str, Any] | None:
    """종목 정보 패널 (S11b): 유형·배수, 거래정지, 지정 사항(VI 뺌), 상장일, 발행주식수, 상하한가(국내).
    지정 사항·상하한가는 따로 실패해도 그 칸만 null(로그만)."""
    listed = checked(listing, market, code)
    if listed is None:
        return None
    r = ref(listed)
    try:
        src, feed = registry.get(StockInfoFeed, market)
    except NotConnected:
        return panel("not_connected")
    except Unsupported:
        return panel("unsupported")
    owner = registry.owner(src)
    today = local_today(market, registry.now())
    ikey = ("info", src, owner, r, today)
    got = _get(ikey)
    if got is None:
        try:
            got = feed.info([r]).get(r)
        except ProviderError as e:
            log.info("info unavailable %s/%s: %s", market, code, e)
            got = None
        if got is None:
            return panel("unavailable", src)
        _put(ikey, got, 86400)
    dec = DECIMALS[market]
    limits = None
    if market == "kr":
        lkey = ("limits", src, owner, r, today)
        lim = _get(lkey)
        if lim is None:
            try:
                lim = _put(lkey, registry.of(src, LimitsFeed, market).limits(r), 86400)
            except ProviderError as e:
                log.info("limits unavailable %s/%s: %s", market, code, e)
        if lim is not None and lim.upper is not None and lim.lower is not None:
            limits = {"upper": chart.round_price(dec, lim.upper), "lower": chart.round_price(dec, lim.lower)}
    nkey = ("notices", src, owner, r)
    notices = _get(nkey)
    if notices is None:
        try:
            notices = _put(nkey, registry.of(src, LimitsFeed, market).notices(r), NOTICE_TTL_S)
        except ProviderError as e:  # 지정 사항 칸만 없음 (스펙 S11b 상태)
            log.info("notices unavailable %s/%s: %s", market, code, e)
    data = {
        "name_en": got.name_en,
        "kind": got.kind,
        "leverage": None if got.leverage is None else float(got.leverage),
        "suspended": got.suspended,
        "listed_on": None if got.listed_on is None else got.listed_on.isoformat(),
        "shares": got.shares,
        "limits": limits,
        "notices": None if notices is None else [
            {"code": n.code, "start": n.start and n.start.isoformat(), "end": n.end and n.end.isoformat()}
            for n in notices if not n.code.startswith(HIDDEN_NOTICES)],
    }
    return panel("ok", src, data=data)


def investors(listing: ListingSource, registry: Registry, market: Market, code: str) -> dict[str, Any] | None:
    """투자자별 매매 패널 (S11g): 최근 20일 개인·외국인·기관 순매수(주), 외국인 보유율(%, 소수 2자리). 1시간 메모리."""
    listed = checked(listing, market, code)
    if listed is None:
        return None
    r = ref(listed)
    try:
        src, feed = registry.get(InvestorFlowFeed, r.scope)
    except NotConnected:
        return panel("not_connected")
    except Unsupported:
        return panel("unsupported")
    key = ("investors", src, registry.owner(src), r)
    got = _get(key)
    if got is not None:
        return got
    try:
        days = feed.investor_flow(r, INVESTOR_DAYS)
    except ProviderError as e:
        log.info("investors unavailable %s/%s: %s", market, code, e)
        last = _last(key)
        return {**last, "stale": True} if last is not None else panel("unavailable", src)
    rows = [{"date": d.day.isoformat(), "individual": d.individual, "foreign": d.foreign,
             "institution": d.institution, "provisional": d.provisional,
             "foreign_rate": None if d.foreign_rate is None else chart.round_price(2, d.foreign_rate * 100)}
            for d in days]
    return _put(key, panel("ok", src, data={"rows": rows}), INVESTOR_TTL_S)


def minute_chart(registry: Registry, r: Ref, dec: int) -> dict[str, Any]:
    """1일 차트(분봉, S11d). 장 전·휴장이면 직전 거래일. 오늘 분봉이 아직 없으면 직전 거래일.
    state = ok | not_connected | unsupported | unavailable (D112 상태를 차트 칸 안에)."""
    shell: dict[str, Any] = {"range": "1d", "interval": "min", "bars": [], "from": 0}
    try:
        src, feed = registry.get(MinuteFeed, r.scope)
    except NotConnected:
        return {**shell, "state": "not_connected"}
    except Unsupported:
        return {**shell, "state": "unsupported"}
    market = market_of(r.scope) or "kr"
    sess = session(registry, src, market)
    today = sess.day if sess is not None else local_today(r.scope, registry.now())
    prev = _prev_business_day(sess, today)
    days = [prev] if sess is not None and sess.phase in ("before", "holiday") else [today, prev]
    open_now = sess is not None and sess.phase in OPEN_PHASES
    for day in days:
        key = ("minutes", src, registry.owner(src), r, day)
        bars = _get(key)
        if bars is None:
            old = _last(key) if open_now and day == today else None
            try:
                if old:  # 장중: 마지막 봉부터 이어 받기(최신 페이지만). 마지막 봉은 아직 자라는 중이라 다시 받음
                    new = feed.minutes(r, day, after=old[-1].t - timedelta(minutes=1))
                    bars = [b for b in old if b.t < old[-1].t] + [b for b in new if b.t >= old[-1].t]
                    if not new:
                        bars = old
                else:
                    bars = feed.minutes(r, day)
            except ProviderError as e:
                log.info("minutes unavailable %s/%s: %s", r.scope, r.code, e)
                if old:
                    return _minute_view(dec, old, day, today, stale=True)
                return {**shell, "state": "unavailable"}
            _put(key, bars, LIVE_TTL_S if (open_now and day == today) else CLOSED_TTL_MAX_S)
        if bars:
            return _minute_view(dec, bars, day, today)
    return {**shell, "state": "unavailable"}


def _minute_view(dec: int, bars: list[Ohlcv], day: date, today: date, stale: bool = False) -> dict[str, Any]:
    """분봉 시각은 한국 시각으로 낸다(사용자 결정: 화면 시각 전부 한국 시각, 미국 날짜는 미국 거래일)."""
    local = [Ohlcv(b.t.astimezone(KST), b.open, b.high, b.low, b.close, b.volume) for b in bars]  # type: ignore[union-attr]
    return {**chart.minute_view(dec, chart.candles(local, dec)), "state": "ok", "day": day.isoformat(),
            "today": day == today, "stale": stale}


def with_minutes(registry: Registry, r: Ref, dec: int, bars: list[chart.Candle], rng: str,
                 interval: str) -> dict[str, Any]:
    """화면 숫자. 1일이면 머리·일별 시세는 일봉(1개월 기준) 그대로, 차트 자리만 분봉 (S11d: 머리 값은 다시 계산 안 함)."""
    if rng != "1d":
        return chart.view(dec, bars, rng, interval)
    numbers = chart.view(dec, bars, "1m", "d")
    numbers["chart"] = minute_chart(registry, r, dec)
    return numbers
