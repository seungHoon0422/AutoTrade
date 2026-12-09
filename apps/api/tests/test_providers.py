"""시세 공급자 구조 (S11, docs/steps/S11.arch.md, D106~D117). 네트워크 없음.

토스 기능은 스펙(openapi.json) 응답 example(tests/fixtures/toss_examples.json)을 가짜 transport에 물려 도메인 모델 변환을 본다.
"""
import ast
import json
import logging
import re
import stat
import threading
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.providers import config, registry
from app.providers.auth import Secret
from app.providers.base import (
    CAPABILITIES, DailyFeed, ERRORS, AuthFailed, FxFeed, InvestorFlowFeed, LimitsFeed, ListingFeed, MinuteFeed,
    NotConnected, NotFound, Ohlcv, ProviderError, QuoteFeed, RankingFeed, RateLimited, Ref, SessionFeed,
    StockInfoFeed, Unavailable, Unsupported, aware,
)
from app.providers.fake import FakeProvider
from app.providers.fdr import FdrProvider
from app.providers.fdr.candles import FdrDaily
from app.providers.http import ForbiddenRoute
from app.providers.registry import Registry, get_registry
from app.providers.toss import client as tc
from app.providers.toss.feeds import TossProvider

TESTS = Path(__file__).resolve().parent
APP_DIR = TESTS.parent / "app"
PY_FILES = sorted(APP_DIR.rglob("*.py"))
EX = json.loads((TESTS / "fixtures" / "toss_examples.json").read_text("utf-8"))["paths"]
NOW = datetime(2026, 3, 25, 1, 0, tzinfo=timezone.utc)  # 10:00 KST


def ex(path, name, status="200", method="GET"):
    return EX[f"{method} {path}"][status][name]


# ---- 가짜 토스 서버 ------------------------------------------------------------------

class Server:
    """경로 → 응답 표. 토큰 발급 수·받은 요청을 센다. handler(request) → httpx.Response | None 로 덮어쓸 수 있다."""

    def __init__(self, table=None, handler=None):
        self.table = table or {}
        self.handler = handler
        self.tokens = 0
        self.requests = []
        self.lock = threading.Lock()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        with self.lock:
            self.requests.append(request)
            if request.url.path == "/oauth2/token":
                self.tokens += 1
                return httpx.Response(200, json={"access_token": f"tok{self.tokens}", "token_type": "Bearer",
                                                 "expires_in": 86400})
            assert request.headers["Authorization"].startswith("Bearer tok")
            if self.handler:
                got = self.handler(request)
                if got is not None:
                    return got
            body = self.table.get(request.url.path)
            if callable(body):
                body = body(request)
            if body is None:
                return httpx.Response(404, json=ex("/api/v1/prices", "default", "404"))
            return httpx.Response(200, json=body)

    def paths(self):
        return [r.url.path for r in self.requests]


def toss(tmp_path, server, now=NOW, clock=None):
    return TossProvider(("cid", Secret("s3cr3t-value")), tc.HOST, tmp_path, transport=httpx.MockTransport(server),
                        now=lambda: now, clock=clock, sleep=lambda s: None, edge=None)


def feeds(tmp_path, server, **kw):
    return toss(tmp_path, server, **kw)._feeds


KR = Ref("kr", "005930")
US = Ref("us", "AAPL")


# ---- 토스 기능 = 스펙 example → 도메인 모델 ----------------------------------------------

def test_quotes_kr_us_partial(tmp_path):
    def prices(req):
        syms = req.url.params["symbols"].split(",")
        rows = []
        if "005930" in syms:
            rows += ex("/api/v1/prices", "krStock")["result"]
        if "AAPL" in syms:
            rows += ex("/api/v1/prices", "usStock")["result"]
        return {"result": rows}

    f = feeds(tmp_path, Server({tc.PRICES: prices}))
    got = f.quotes([KR, US, Ref("kr", "000660")])
    assert set(got) == {KR, US}  # 부분 결과: 없는 종목은 키가 빠진다
    assert got[KR].last == Decimal("72000") and got[KR].currency == "KRW"
    assert got[US].last == Decimal("185.70") and got[US].currency == "USD"
    assert got[KR].at == datetime(2026, 3, 25, 0, 30, 0, 123000, tzinfo=timezone.utc)
    assert got[US].at.tzinfo == timezone.utc


def test_quotes_index_and_fx(tmp_path):
    server = Server({tc.INDICATOR_PRICES: ex("/api/v1/market-indicators/prices", "indices"),
                     tc.EXCHANGE_RATE: ex("/api/v1/exchange-rate", "usdToKrwUp")})
    got = feeds(tmp_path, server).quotes([Ref("kr_index", "KS11"), Ref("kr_index", "KQ11"), Ref("fx", "USDKRW")])
    assert got[Ref("kr_index", "KS11")].last == Decimal("2812.45") and got[Ref("kr_index", "KS11")].currency is None
    assert got[Ref("kr_index", "KQ11")].last == Decimal("845.32")
    assert got[Ref("fx", "USDKRW")].last == Decimal("1375") and got[Ref("fx", "USDKRW")].currency == "KRW"
    sent = [r for r in server.requests if r.url.path == tc.INDICATOR_PRICES][0]
    assert sent.url.params["symbols"] == "KOSPI,KOSDAQ"  # 우리 코드 → 토스 심볼은 공급자 안에서


def test_index_timestamp_null_is_none(tmp_path):
    body = {"result": [{"symbol": "KOSPI", "timestamp": None, "lastPrice": "2812.45"}]}  # 첫 실호출: null
    got = feeds(tmp_path, Server({tc.INDICATOR_PRICES: body})).quotes([Ref("kr_index", "KS11")])
    assert got[Ref("kr_index", "KS11")].at is None


def test_price_limits_kr_and_us_null(tmp_path):
    def limits(req):
        return ex("/api/v1/price-limits", "krStock" if req.url.params["symbol"] == "005930" else "usStock")

    f = feeds(tmp_path, Server({tc.PRICE_LIMITS: limits}))
    kr = f.limits(KR)
    assert (kr.upper, kr.lower) == (Decimal("93000"), Decimal("50400")) and kr.at.tzinfo == timezone.utc
    us = f.limits(US)
    assert us.upper is None and us.lower is None


def test_daily_kr_ascending_local_dates_and_paging(tmp_path):
    pages = {None: ex("/api/v1/candles", "dailyCandles"), "2026-03-24T00:00:00+09:00": ex("/api/v1/candles", "lastPage")}
    server = Server({tc.CANDLES: lambda req: pages[req.url.params.get("before")]})
    bars = feeds(tmp_path, server).daily(KR, date(2026, 3, 1))
    assert [b.t for b in bars] == [date(2026, 3, 20), date(2026, 3, 24), date(2026, 3, 25)]  # 오름차순, 현지 날짜
    assert bars[-1] == Ohlcv(date(2026, 3, 25), Decimal("71600"), Decimal("72300"), Decimal("71500"), Decimal("72000"),
                             3521000)
    first = server.requests[1]
    assert first.url.params["adjusted"] == "true" and first.url.params["interval"] == "1d"
    assert int(first.url.params["count"]) <= 200
    assert len([p for p in server.paths() if p == tc.CANDLES]) == 2


def test_daily_since_stops_paging(tmp_path):
    server = Server({tc.CANDLES: ex("/api/v1/candles", "dailyCandles")})
    bars = feeds(tmp_path, server).daily(KR, date(2026, 3, 25))
    assert [b.t for b in bars] == [date(2026, 3, 25)]
    assert server.paths().count(tc.CANDLES) == 1  # 가장 오래된 봉이 since 전 → 더 안 받음


def test_daily_us_date_is_new_york(tmp_path):
    """첫 실호출: 미국 1d timestamp = 미국 날짜 00:00 ET(14:00 KST) → 날짜는 ET 기준."""
    body = {"result": {"candles": [
        {"timestamp": "2026-12-08T14:00:00+09:00", "openPrice": "190", "highPrice": "192", "lowPrice": "189",
         "closePrice": "191.5", "volume": "130000", "currency": "USD"},
        {"timestamp": "2026-12-05T14:00:00+09:00", "openPrice": "188", "highPrice": "190", "lowPrice": "187",
         "closePrice": "189.25", "volume": "50000000", "currency": "USD"}], "nextBefore": None}}
    server = Server({tc.CANDLES: body})
    bars = feeds(tmp_path, server, now=datetime(2026, 12, 8, 13, 17, tzinfo=timezone.utc)).daily(
        Ref("us", "BRK-B"), date(2026, 12, 1))
    assert [b.t for b in bars] == [date(2026, 12, 5), date(2026, 12, 8)]
    assert server.requests[1].url.params["symbol"] == "BRK.B"  # 우리 BRK-B ↔ 토스 BRK.B


def test_index_daily_and_minutes(tmp_path):
    server = Server({"/api/v1/market-indicators/KOSPI/candles": ex("/api/v1/market-indicators/{symbol}/candles",
                                                                   "dailyCandles")})
    bars = feeds(tmp_path, server, now=datetime(2026, 6, 11, 7, 0, tzinfo=timezone.utc)).daily(
        Ref("kr_index", "KS11"), date(2026, 6, 10))
    assert [(b.t, b.close) for b in bars] == [(date(2026, 6, 10), Decimal("2798.1")), (date(2026, 6, 11), Decimal("2812.45"))]


def test_minutes_end_time_and_day(tmp_path):
    server = Server({tc.CANDLES: ex("/api/v1/candles", "minuteCandles")})
    bars = feeds(tmp_path, server).minutes(KR, date(2026, 3, 25))
    assert [b.t for b in bars] == [datetime(2026, 3, 25, 0, 31, tzinfo=timezone.utc),
                                   datetime(2026, 3, 25, 0, 32, tzinfo=timezone.utc)]  # 봉 끝 시각, 오름차순
    assert bars[-1].close == Decimal("72050") and bars[-1].volume == 15200


def test_stock_info(tmp_path):
    def stocks(req):
        rows = ex("/api/v1/stocks", "multiple")["result"] + ex("/api/v1/stocks", "etf")["result"]
        return {"result": rows}

    got = feeds(tmp_path, Server({tc.STOCKS: stocks})).info([KR, US, Ref("kr", "069500")])
    s = got[KR]
    assert (s.name, s.name_en, s.segment, s.kind, s.common) == ("삼성전자", "SamsungElec", "KOSPI", "stock", True)
    assert s.listed_on == date(1975, 6, 11) and s.shares == 5919637922 and s.suspended is False
    assert s.leverage is None and s.currency == "KRW"
    assert got[US].name == "애플" and got[US].suspended is None and got[US].currency == "USD"
    etf = got[Ref("kr", "069500")]
    assert etf.kind == "etf" and etf.leverage == Decimal("1")


def test_universe(tmp_path):
    def all_(req):
        return ex("/api/v1/stocks/all", "kospi" if req.url.params["market"] in ("KOSPI", "KOSDAQ") else "nasdaq")

    server = Server({tc.STOCKS_ALL: all_})
    kr = feeds(tmp_path, server).universe("kr")
    assert [(b.ref, b.name, b.kind, b.segment) for b in kr][:2] == [
        (KR, "삼성전자", "stock", "KOSPI"), (Ref("kr", "069500"), "KODEX 200", "etf", "KOSPI")]
    assert [r.url.params["market"] for r in server.requests if r.url.path == tc.STOCKS_ALL] == ["KOSPI", "KOSDAQ"]
    us = feeds(tmp_path, server).universe("us")
    assert us[0].name == "애플" and {b.segment for b in us} == {"NYSE", "NASDAQ", "AMEX"}


def test_notices(tmp_path):
    server = Server({"/api/v1/stocks/005930/warnings": ex("/api/v1/stocks/{symbol}/warnings", "withWarnings")})
    got = feeds(tmp_path, server).notices(KR)
    assert [(n.code, n.start, n.end) for n in got] == [("OVERHEATED", date(2026, 3, 20), date(2026, 3, 27)),
                                                      ("VI_STATIC", date(2026, 3, 26), None)]


def test_investor_flow(tmp_path):
    server = Server({"/api/v1/stocks/005930/investor-trading": ex("/api/v1/stocks/{symbol}/investor-trading", "daily")})
    days = feeds(tmp_path, server).investor_flow(KR, 2)
    assert [d.day for d in days] == [date(2026, 7, 17), date(2026, 7, 16)]
    today, done = days
    assert today.provisional and today.individual is None and today.other is None and today.foreign_rate is None
    assert (today.foreign, today.institution) == (119900, -113200)
    assert not done.provisional and (done.individual, done.foreign, done.institution, done.other) == (
        291850, -319700, 37900, -14200)
    assert done.foreign_rate == Decimal("0.5089")


def test_investor_flow_us_unsupported(tmp_path):
    def handler(req):
        return httpx.Response(400, json=ex("/api/v1/stocks/{symbol}/investor-trading", "unsupportedMarket", "400"))

    with pytest.raises(Unsupported):
        feeds(tmp_path, Server(handler=handler)).investor_flow(Ref("kr", "0101N0"), 5)
    with pytest.raises(Unsupported):  # 미국은 부르기 전에
        feeds(tmp_path, Server()).investor_flow(US, 5)


def test_fx_rate(tmp_path):
    server = Server({tc.EXCHANGE_RATE: ex("/api/v1/exchange-rate", "usdToKrwDown")})
    fx = feeds(tmp_path, server).rate("USDKRW", datetime(2026, 3, 24, 6, 30, tzinfo=timezone.utc))
    assert fx.mid == Decimal("1375") and fx.at == datetime(2026, 3, 25, 0, 30, tzinfo=timezone.utc)
    params = server.requests[1].url.params
    assert (params["baseCurrency"], params["quoteCurrency"], params["dateTime"]) == (
        "USD", "KRW", "2026-03-24T15:30:00+09:00")
    with pytest.raises(Unsupported):
        feeds(tmp_path, server).rate("EURKRW")


@pytest.mark.parametrize("example, now, phase, nxt", [
    ("businessDay", datetime(2026, 3, 25, 1, 0, tzinfo=timezone.utc), "regular", "2026-03-25T06:30:00+00:00"),
    ("businessDay", datetime(2026, 3, 24, 22, 0, tzinfo=timezone.utc), "before", "2026-03-24T23:00:00+00:00"),
    ("businessDay", datetime(2026, 3, 25, 12, 0, tzinfo=timezone.utc), "closed", "2026-03-25T23:00:00+00:00"),
    ("businessDay", datetime(2026, 3, 25, 7, 0, tzinfo=timezone.utc), "after", "2026-03-25T11:00:00+00:00"),
    ("holidayToday", datetime(2026, 5, 5, 1, 0, tzinfo=timezone.utc), "holiday", "2026-05-05T23:00:00+00:00"),
])
def test_session_kr(tmp_path, example, now, phase, nxt):
    server = Server({tc.CALENDAR_KR: ex("/api/v1/market-calendar/KR", example)})
    s = feeds(tmp_path, server).session("kr", now)
    assert (s.market, s.phase, s.next_change.isoformat()) == ("kr", phase, nxt)


def test_session_us_regular_and_day_market(tmp_path):
    server = Server({tc.CALENDAR_US: ex("/api/v1/market-calendar/US", "businessDay")})
    f = feeds(tmp_path, server)
    assert f.session("us", datetime(2026, 3, 25, 14, 0, tzinfo=timezone.utc)).phase == "regular"  # 23:00 KST
    assert f.session("us", datetime(2026, 3, 25, 1, 0, tzinfo=timezone.utc)).phase == "day"  # 10:00 KST 데이마켓
    assert f.session("us", datetime(2026, 3, 25, 9, 0, tzinfo=timezone.utc)).phase == "pre"  # 18:00 KST
    assert f.session("us", datetime(2026, 3, 25, 1, 0, tzinfo=timezone.utc)).day == date(2026, 3, 25)


def test_ranking(tmp_path):
    server = Server({tc.RANKINGS: ex("/api/v1/rankings", "marketTradingAmount")})
    r = feeds(tmp_path, server).ranking("kr", "amount")
    assert r.as_of == datetime(2026, 6, 10, 5, 30, tzinfo=timezone.utc) and r.currency == "KRW"
    first = r.rows[0]
    assert (first.rank, first.ref, first.last, first.base, first.change, first.volume, first.amount) == (
        1, KR, Decimal("56500"), Decimal("55800"), Decimal("0.0125"), 18432100, Decimal("1041436650000"))
    params = server.requests[1].url.params
    assert (params["type"], params["marketCountry"], params["duration"], params["count"]) == (
        "MARKET_TRADING_AMOUNT", "KR", "1d", "100")
    with pytest.raises(Unsupported):  # 토스 고객 체결 순위 등은 부르지 않는다 (D93)
        feeds(tmp_path, server).ranking("kr", "TOSS_SECURITIES_TRADING_VOLUME")


def test_ranking_us_symbols_and_empty(tmp_path):
    body = {"result": {"rankedAt": "2026-12-08T22:17:00+09:00", "rankings": [
        {"rank": 1, "symbol": "BRK.B", "currency": "USD", "price": {"lastPrice": "480.1", "basePrice": "478",
                                                                    "changeRate": "0.0044"},
         "tradingVolume": "100", "tradingAmount": "48010"}]}}
    r = feeds(tmp_path, Server({tc.RANKINGS: body})).ranking("us", "volume")
    assert r.rows[0].ref == Ref("us", "BRK-B") and r.currency == "USD"
    empty = feeds(tmp_path, Server({tc.RANKINGS: ex("/api/v1/rankings", "emptyRankings")})).ranking("kr", "gainers")
    assert empty.rows == [] and empty.as_of is None


# ---- 오류 매핑 (S11.arch 5절) ------------------------------------------------------------

def test_404_is_not_found(tmp_path):
    with pytest.raises(NotFound):
        feeds(tmp_path, Server()).limits(KR)


def test_429_blocks_group_without_retry(tmp_path):
    def handler(req):
        if req.url.path == tc.STOCKS:
            return httpx.Response(429, headers={"Retry-After": "5"}, json=ex("/api/v1/stocks", "default", "429"))
        return None

    server = Server({tc.PRICES: ex("/api/v1/prices", "krStock")}, handler=handler)
    f = feeds(tmp_path, server)
    with pytest.raises(RateLimited) as e:
        f.info([KR])
    assert e.value.retry_after == 5
    with pytest.raises(RateLimited):
        f.info([KR])  # 그 그룹은 Retry-After까지 막힘(네트워크 안 감)
    assert server.paths().count(tc.STOCKS) == 1
    assert KR in f.quotes([KR])  # 다른 그룹은 그대로


def _rate_feeds(tmp_path, server, sleeps):
    return TossProvider(("cid", Secret("s3cr3t-value")), tc.HOST, tmp_path, transport=httpx.MockTransport(server),
                        now=lambda: NOW, sleep=sleeps.append, edge=None)._feeds


def test_429_waits_retry_after_then_retries(tmp_path):
    """일시 429: Retry-After(3초 이하)만큼 기다렸다 같은 요청을 다시 → 성공 (QA 반려 1)."""
    n = {"v": 0}

    def handler(req):
        if req.url.path == tc.STOCKS:
            n["v"] += 1
            if n["v"] == 1:
                return httpx.Response(429, headers={"Retry-After": "1"}, json=ex("/api/v1/stocks", "default", "429"))
            return httpx.Response(200, json={"result": ex("/api/v1/stocks", "multiple")["result"]})
        return None

    sleeps = []
    got = _rate_feeds(tmp_path, Server(handler=handler), sleeps).info([KR])
    assert KR in got and n["v"] == 2
    assert any(0.5 < s <= 1.0 for s in sleeps)  # 막힌 시간만큼 기다림


def test_429_backoff_without_header_and_gives_up_after_two(tmp_path):
    calls = []

    def handler(req):
        if req.url.path == tc.STOCKS:
            calls.append(1)
            return httpx.Response(429, json=ex("/api/v1/stocks", "default", "429"))
        return None

    sleeps = []
    with pytest.raises(RateLimited):
        _rate_feeds(tmp_path, Server(handler=handler), sleeps).info([KR])
    assert len(calls) == 3  # 처음 + 다시 2회
    waits = [s for s in sleeps if s >= 0.3]
    assert len(waits) == 2 and waits[0] <= 0.5 and waits[1] <= 1.0  # 0.5초, 1초 백오프


def test_rate_spacing_from_start():
    """처음부터 몰아 쓰지 않음: 첫 요청만 바로, 다음부터 1 ÷ 한도 간격 (시작 직후 1초 몰림 429 방지)."""
    from app.providers.http import _Bucket

    sleeps = []
    b = _Bucket(4.0, sleeps.append)
    for _ in range(3):
        b.take()
    assert len(sleeps) == 2 and all(0.2 < s <= 0.25 for s in sleeps)


def test_edge_wait_skips_start_of_second():
    """토스 초 시작 무렵(0.97~0.28)엔 보내지 않고 0.28까지 기다린다 (D130). 그 밖은 바로."""
    from app.providers.http import _Bucket, edge_wait

    assert tc.EDGE == (0.97, 0.28)
    assert edge_wait(tc.EDGE, 100.10) == pytest.approx(0.18)
    assert edge_wait(tc.EDGE, 100.00) == pytest.approx(0.28)
    assert edge_wait(tc.EDGE, 100.98) == pytest.approx(0.30)  # 초를 넘어 감싸는 구간
    assert edge_wait(tc.EDGE, 100.28) == 0 and edge_wait(tc.EDGE, 100.5) == 0 and edge_wait(tc.EDGE, 100.96) == 0
    assert edge_wait(None, 100.1) == 0
    sleeps = []
    b = _Bucket(100.0, sleeps.append, edge=tc.EDGE, wall=lambda: 1_700_000_000.05)
    b.take()
    assert sleeps == [pytest.approx(0.23)]
    sleeps.clear()
    _Bucket(100.0, sleeps.append, edge=tc.EDGE, wall=lambda: 1_700_000_000.5).take()
    assert sleeps == []


def test_chart_group_is_serial(tmp_path):
    """차트 그룹은 동시에 하나씩 (여러 페이지·여러 칸이 한꺼번에 몰리지 않게)."""
    import time as _time

    live = {"now": 0, "max": 0}
    lock = threading.Lock()

    def handler(req):
        if req.url.path == tc.CANDLES:
            with lock:
                live["now"] += 1
                live["max"] = max(live["max"], live["now"])
            _time.sleep(0.02)
            with lock:
                live["now"] -= 1
            return httpx.Response(200, json=ex("/api/v1/candles", "minuteCandles"))
        return None

    f = feeds(tmp_path, Server(handler=handler))
    threads = [threading.Thread(target=lambda: f.minutes(KR, date(2026, 3, 25))) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert live["max"] == 1


def test_index_minutes_keep_timestamp(tmp_path):
    """지표 분봉도 받은 시각 그대로(D118): 09:31·09:32 → 1분 더하지 않음."""
    body = ex("/api/v1/candles", "minuteCandles")
    server = Server({"/api/v1/market-indicators/KOSPI/candles": body})
    bars = feeds(tmp_path, server).minutes(Ref("kr_index", "KS11"), date(2026, 3, 25))
    assert [b.t for b in bars] == [datetime(2026, 3, 25, 0, 31, tzinfo=timezone.utc),
                                   datetime(2026, 3, 25, 0, 32, tzinfo=timezone.utc)]


def test_5xx_and_network_retry_once(tmp_path):
    n = {"v": 0}

    def flaky(req):
        if req.url.path == tc.PRICES:
            n["v"] += 1
            if n["v"] == 1:
                return httpx.Response(503)
        return None

    server = Server({tc.PRICES: ex("/api/v1/prices", "krStock")}, handler=flaky)
    assert KR in feeds(tmp_path, server).quotes([KR])  # 0.5초 뒤 1회 재시도로 성공
    always = Server(handler=lambda req: httpx.Response(502))
    with pytest.raises(Unavailable):
        feeds(tmp_path, always).quotes([KR])
    assert always.paths().count(tc.PRICES) == 2  # 처음 + 재시도 1회

    def boom(req):
        raise httpx.ConnectError("down")

    def net(req):
        if req.url.path == "/oauth2/token":
            return httpx.Response(200, json={"access_token": "tok1", "expires_in": 86400})
        return boom(req)

    calls = []
    p = TossProvider(("cid", Secret("x")), tc.HOST, tmp_path / "n",
                     transport=httpx.MockTransport(lambda r: calls.append(r.url.path) or net(r)), sleep=lambda s: None)
    with pytest.raises(Unavailable):
        p._feeds.quotes([KR])
    assert calls.count(tc.PRICES) == 2


def test_bad_request_and_shape_are_unavailable(tmp_path):
    bad = Server(handler=lambda req: httpx.Response(400, json=ex("/api/v1/prices", "invalidBatchSize", "400")))
    with pytest.raises(Unavailable):
        feeds(tmp_path, bad).quotes([KR])
    with pytest.raises(Unavailable):
        feeds(tmp_path, Server({tc.PRICES: {"unexpected": []}})).quotes([KR])
    with pytest.raises(Unavailable):
        feeds(tmp_path, Server({tc.CANDLES: {"result": {"candles": [{"timestamp": "x", "closePrice": "1"}]}}})).daily(
            KR, date(2026, 1, 1))


def test_unsupported_symbol_index(tmp_path):
    def handler(req):
        return httpx.Response(400, json=ex("/api/v1/market-indicators/prices", "unsupportedSymbol", "400"))

    with pytest.raises(Unsupported):
        feeds(tmp_path, Server(handler=handler)).quotes([Ref("kr_index", "KS11")])


# ---- 토큰 (D96·D109) ---------------------------------------------------------------------

def test_token_reuse_file_mode_and_refresh_before_expiry(tmp_path):
    server = Server({tc.PRICES: ex("/api/v1/prices", "krStock")})
    now = [1_000_000.0]
    p = toss(tmp_path, server, clock=lambda: now[0])
    p._feeds.quotes([KR])
    p._feeds.quotes([KR])
    assert server.tokens == 1
    tok = tmp_path / "token.json"
    assert stat.S_IMODE(tok.stat().st_mode) == 0o600
    assert "s3cr3t-value" not in tok.read_text()
    toss(tmp_path, server, clock=lambda: now[0])._feeds.quotes([KR])  # 다른 객체(재시작) = 파일 토큰 그대로
    assert server.tokens == 1
    now[0] += 86400 - 599  # 만료 10분 전 안쪽 → 재발급
    p._feeds.quotes([KR])
    assert server.tokens == 2


def test_token_revoked_reissues_once_then_auth_failed(tmp_path):
    state = {"revoke": 1}

    def handler(req):
        if state["revoke"] > 0:
            state["revoke"] -= 1
            return httpx.Response(401, json=ex("/api/v1/stocks", "tokenRevoked", "401"))
        return None

    server = Server({tc.PRICES: ex("/api/v1/prices", "krStock")}, handler=handler)
    f = feeds(tmp_path, server)
    assert KR in f.quotes([KR])
    assert server.tokens == 2 and server.paths().count(tc.PRICES) == 2  # 재발급 1번, 재시도 1번
    state["revoke"] = 2
    with pytest.raises(AuthFailed):
        f.quotes([KR])
    assert server.tokens == 3  # 또 실패하면 더 발급하지 않는다


def test_token_issue_failure_is_auth_failed_and_no_secret_in_logs(tmp_path, caplog):
    def token_denied(req):
        if req.url.path == "/oauth2/token":
            return httpx.Response(403, json=ex("/oauth2/token", "default", "403", "POST"))
        return httpx.Response(200, json={})

    caplog.set_level(logging.DEBUG)
    p = TossProvider(("cid", Secret("s3cr3t-value")), tc.HOST, tmp_path, transport=httpx.MockTransport(token_denied),
                     sleep=lambda s: None)
    with pytest.raises(AuthFailed) as e:
        p._feeds.quotes([KR])
    text = caplog.text + str(e.value) + repr(p) + repr(p._feeds.http) + repr(p._feeds.http.auth)
    assert "s3cr3t-value" not in text and "cid" not in text.replace("client_id", "")


def test_no_token_or_secret_in_logs_on_errors(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    server = Server(handler=lambda req: httpx.Response(500, json=ex("/api/v1/prices", "default", "500")))
    with pytest.raises(Unavailable):
        feeds(tmp_path, server).quotes([KR])
    assert "tok1" not in caplog.text and "s3cr3t-value" not in caplog.text
    assert "01HXYZABCDEFG123456789" in caplog.text  # requestId만 남긴다


def test_concurrent_issue_once(tmp_path):
    server = Server({tc.PRICES: ex("/api/v1/prices", "krStock")})
    providers = [toss(tmp_path, server) for _ in range(4)]
    threads = [threading.Thread(target=p._feeds.quotes, args=([KR],)) for p in providers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert server.tokens == 1


def test_secret_never_formats():
    s = Secret("abc")
    assert repr(s) == str(s) == f"{s}" == "<hidden>" and "abc" not in f"{[s]}{ {'k': s} }"
    assert s.reveal() == "abc" and s == Secret("abc") and hash(s) == hash(Secret("abc"))


# ---- 허용 경로 (D97·D110) ------------------------------------------------------------------

def test_forbidden_route_blocked_before_network(tmp_path):
    server = Server()
    http = feeds(tmp_path, server).http
    with pytest.raises(ForbiddenRoute):
        http.get("/api/v1/sectors/rankings")  # 섹터 순위·요약·ETF는 허용 표 밖 (D126)
    with pytest.raises(ForbiddenRoute):
        http.get("/api/v1/sectors/{sectorId}/etfs", {"sectorId": "1"})
    with pytest.raises(ForbiddenRoute):
        http.get("/api/v1/rankings/investor-trading")
    with pytest.raises(ForbiddenRoute):
        http.get(tc.WARNINGS, {"symbol": "../accounts"})  # 경로 인자 형식 밖
    with pytest.raises(ForbiddenRoute):
        http._post_form("/api/v1/prices", {})  # GET 경로를 POST로
    assert server.requests == []


# 허용 경로 = 정해 둔 집합과 정확히 같음 (D128). 새 경로는 이 표를 같이 고쳐야 들어간다
ALLOWED_S11 = {
    ("POST", "/oauth2/token", "AUTH"),
    ("GET", "/api/v1/prices", "MARKET_DATA"), ("GET", "/api/v1/price-limits", "MARKET_DATA"),
    ("GET", "/api/v1/candles", "MARKET_DATA_CHART"), ("GET", "/api/v1/stocks", "STOCK"),
    ("GET", "/api/v1/stocks/all", "STOCK_ALL"), ("GET", "/api/v1/stocks/{symbol}/warnings", "STOCK"),
    ("GET", "/api/v1/stocks/{symbol}/investor-trading", "STOCK_TRADING_TREND"),
    ("GET", "/api/v1/exchange-rate", "MARKET_INFO"), ("GET", "/api/v1/market-calendar/KR", "MARKET_INFO"),
    ("GET", "/api/v1/market-calendar/US", "MARKET_INFO"), ("GET", "/api/v1/rankings", "RANKING"),
    ("GET", "/api/v1/market-indicators/prices", "MARKET_INDICATOR"),
    ("GET", "/api/v1/market-indicators/{symbol}/candles", "MARKET_INDICATOR_CHART"),
}
ALLOWED_S12 = {
    ("GET", "/api/v1/orderbook", "MARKET_DATA"), ("GET", "/api/v1/trades", "MARKET_DATA"),  # S12e (D124)
    ("GET", "/api/v1/stocks/{symbol}/program-trades", "STOCK_TRADING_TREND"),  # S12f (D125)
    ("GET", "/api/v1/stocks/{symbol}/short-selling", "STOCK_TRADING_TREND"),
    ("GET", "/api/v1/stocks/{symbol}/credit-trades", "STOCK_TRADING_TREND"),
    ("GET", "/api/v1/stocks/{symbol}/securities-lending", "STOCK_TRADING_TREND"),
    ("GET", "/api/v1/sectors", "SECTOR"), ("GET", "/api/v1/sectors/{sectorId}/stocks", "SECTOR"),  # S12g (D126)
}


def test_routes_table_exact():
    assert [(r.method, r.template) for r in tc.ROUTES if r.method == "POST"] == [("POST", "/oauth2/token")]
    got = [(r.method, r.template, r.group) for r in tc.ROUTES]
    assert len(got) == len(set(got)) and set(got) == ALLOWED_S11 | ALLOWED_S12
    assert set(tc.RATES) == {r.group for r in tc.ROUTES}
    assert tc.RATES["STOCK_ALL"] == 0.8 and tc.RATES["MARKET_DATA"] == 12.0  # 문서 × 0.8


def test_symbol_mapping():
    assert tc.to_symbol(Ref("us", "BRK-B")) == "BRK.B" and tc.to_code("us", "BRK.B") == "BRK-B"
    assert tc.to_symbol(Ref("kr_index", "KS11")) == "KOSPI" and tc.to_code("kr_index", "KOSDAQ") == "KQ11"
    with pytest.raises(Unsupported):
        tc.to_symbol(Ref("us_index", "US500"))


# ---- 키 없음 · 설정 (D111·D114) ------------------------------------------------------------

def test_not_connected_without_keys_makes_no_http(tmp_path):
    p = TossProvider(None, tc.HOST, tmp_path)
    assert p.connected() is False and p._feeds.http is None
    for call in (lambda: p._feeds.quotes([KR]), lambda: p._feeds.ranking("kr", "amount"),
                 lambda: p._feeds.daily(KR, date(2026, 1, 1)), lambda: p._feeds.session("kr", NOW)):
        with pytest.raises(NotConnected):
            call()
    assert not (tmp_path / "token.json").exists()


def test_config_env_first_then_dotenv(tmp_path, monkeypatch):
    import os

    env = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_PATH", env)
    env.write_text("TOSS_CLIENT_ID=\nTOSS_CLIENT_SECRET=\n")
    assert tc.credentials() is None
    env.write_text("TOSS_CLIENT_ID=abc\nTOSS_CLIENT_SECRET=xyz\nMARKET_DATA_PROVIDER=fdr\n")
    cid, secret = tc.credentials()
    assert cid == "abc" and secret.reveal() == "xyz" and repr(secret) == "<hidden>"
    assert config.market_data_provider() == "fdr"
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "toss")
    assert config.market_data_provider() == "toss"  # 환경변수가 먼저
    assert "TOSS_CLIENT_ID" not in os.environ  # os.environ에 안 넣음


@pytest.mark.parametrize("url, ok", [("https://openapi.tossinvest.com", True), ("http://127.0.0.1:8123", True),
                                     ("https://evil.example.com", False), ("http://localhost:8123", False),
                                     ("http://127.0.0.1:8123/x", False)])
def test_base_url_allowed(monkeypatch, url, ok):
    monkeypatch.setenv("TOSS_BASE_URL", url)
    if ok:
        assert tc.base_url() == url
    else:
        with pytest.raises(config.ConfigError):
            tc.base_url()


def test_unknown_provider_fails_startup(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "kis")
    with pytest.raises(config.ConfigError):
        with TestClient(app):
            pass
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "toss")
    monkeypatch.setenv("TOSS_BASE_URL", "https://evil.example.com")
    with pytest.raises(config.ConfigError):
        with TestClient(app):
            pass


# ---- 레지스트리 (D111) -------------------------------------------------------------------

class Stub:
    def __init__(self, name, caps, connected=True):
        self.name, self.owner, self._caps, self._connected = name, name, caps, connected

    def connected(self):
        return self._connected

    def feeds(self):
        return {cap: (f"{self.name}:{cap.__name__}", frozenset(scopes)) for cap, scopes in self._caps.items()}


def test_registry_first_connected_no_fallback_on_error():
    a = Stub("toss", {DailyFeed: {"kr"}, RankingFeed: {"kr"}}, connected=False)
    b = Stub("fdr", {DailyFeed: {"kr", "us_index"}})
    reg = Registry({"toss": a, "fdr": b}, "toss", routes={(DailyFeed, "kr"): ("toss", "fdr")})
    assert reg.get(DailyFeed, "kr") == ("fdr", "fdr:DailyFeed")  # 키 없는 곳은 건너뜀
    with pytest.raises(NotConnected):
        reg.get(RankingFeed, "kr")  # 주는 곳은 있지만 키 없음
    with pytest.raises(Unsupported):
        reg.get(InvestorFlowFeed, "kr")  # 아무도 안 줌
    with pytest.raises(Unsupported):
        reg.get(DailyFeed, "us_index")  # 경로표에 없으면 주 공급자 하나만
    a._connected = True
    assert reg.get(DailyFeed, "kr")[0] == "toss"
    assert reg.of("fdr", DailyFeed, "kr") == "fdr:DailyFeed"
    with pytest.raises(Unsupported):
        reg.of("fdr", RankingFeed, "kr")


def test_get_registry_modes(monkeypatch, tmp_path):
    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    reg = get_registry()
    assert set(reg.providers) == {"toss", "fdr"} and reg.primary == "toss" and reg.writes_files
    assert reg.get(DailyFeed, "kr")[0] == "fdr" and reg.get(DailyFeed, "us_index")[0] == "fdr"  # 키 없음 → FDR
    assert reg.get(ListingFeed, "kr")[0] == "fdr"
    with pytest.raises(NotConnected):
        reg.get(RankingFeed, "kr")
    assert get_registry() is reg  # 같은 설정 = 같은 객체(토큰·한도 메모리)
    monkeypatch.setenv("TOSS_CLIENT_ID", "abc")
    monkeypatch.setenv("TOSS_CLIENT_SECRET", "xyz")
    keyed = get_registry()
    assert keyed is not reg and keyed.get(RankingFeed, "kr")[0] == "toss"
    assert keyed.get(DailyFeed, "kr")[0] == "toss" and keyed.get(ListingFeed, "us")[0] == "toss"  # S11c·S11f
    assert keyed.get(DailyFeed, "us_index")[0] == "fdr" and keyed.get(DailyFeed, "fx")[0] == "fdr"  # D106
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "fdr")
    only = get_registry()
    assert set(only.providers) == {"fdr"}
    with pytest.raises(Unsupported):
        only.get(QuoteFeed, "kr")
    monkeypatch.setenv("AUTOTRADE_PRICES", "fake")
    fake = get_registry()
    assert set(fake.providers) == {"fake"} and not fake.writes_files
    assert fake.get(RankingFeed, "kr")[0] == "fake"
    with pytest.raises(Unsupported):
        fake.get(InvestorFlowFeed, "us")  # 가짜의 "지원 안 함" 경로


# ---- 계약 테스트: fake · toss(가짜 transport) · fdr(가짜 fetch) (D115) ---------------------------

def _fdr_fetch(symbol, start, end):
    return [("2026-03-24", 71200.0, 71800.0, 71000.0, 71600.0, 2984000.0),
            ("2026-03-25", 71600.0, 72300.0, 71500.0, 72000.0, 3521000.0)]


def _contract_providers(tmp_path):
    def prices(req):
        syms = req.url.params["symbols"].split(",")
        return {"result": [r for r in ex("/api/v1/prices", "krStock")["result"] if r["symbol"] in syms]}

    server = Server({tc.CANDLES: ex("/api/v1/candles", "dailyCandles"), tc.PRICES: prices})
    return [
        ("fake", FakeProvider(), Ref("kr", "005930"), date(2026, 11, 1)),
        ("toss", toss(tmp_path, server), Ref("kr", "005930"), date(2026, 3, 24)),
        ("fdr", FdrProvider(daily=FdrDaily(fetch=_fdr_fetch, now=lambda: NOW)), Ref("kr", "005930"), date(2026, 3, 1)),
    ]


def test_contract_daily_quotes_errors(tmp_path):
    for name, prov, ref, since in _contract_providers(tmp_path):
        caps = prov.feeds()
        assert set(caps) <= set(CAPABILITIES), name
        daily = caps[DailyFeed][0]
        bars = daily.daily(ref, since)
        assert bars, name
        assert [b.t for b in bars] == sorted(b.t for b in bars) and len({b.t for b in bars}) == len(bars), name
        assert all(isinstance(b.t, date) and b.t >= since for b in bars), name
        assert all(isinstance(x, Decimal) for b in bars for x in (b.open, b.high, b.low, b.close)), name
        assert all(b.volume is None or isinstance(b.volume, int) for b in bars), name
        if QuoteFeed in caps:
            got = caps[QuoteFeed][0].quotes([ref, Ref("kr", "999990")])
            assert set(got) == {ref}, name  # 부분 결과
            q = got[ref]
            assert isinstance(q.last, Decimal) and (q.at is None or q.at.tzinfo == timezone.utc), name
        try:
            daily.daily(Ref("us_index", "ZZZ"), since)
        except Exception as e:  # 실패는 중립 예외 6종으로만
            assert isinstance(e, ERRORS), (name, type(e))


def test_contract_fake_covers_every_capability():
    prov = FakeProvider()
    f = prov.feeds()
    assert set(f) == set(CAPABILITIES)
    now = prov.now()
    assert f[ListingFeed][0].universe("kr")[0].ref.scope == "kr"
    assert f[StockInfoFeed][0].info([KR])[KR].shares == 5000000000
    assert f[MinuteFeed][0].minutes(KR, date(2026, 12, 4))[0].t.tzinfo == timezone.utc
    r = f[RankingFeed][0].ranking("kr", "amount")
    assert [x.rank for x in r.rows] == list(range(1, len(r.rows) + 1)) and r.as_of.tzinfo == timezone.utc
    us = f[RankingFeed][0].ranking("us", "amount")  # S11f 가짜 미국 표
    assert us.rows[0].ref.code == "MSFT" and us.as_of is None and us.amount_currency == "USD"
    flow = f[InvestorFlowFeed][0].investor_flow(KR, 20)
    assert len(flow) == 20 and flow[0].provisional and flow[0].day > flow[1].day
    assert f[SessionFeed][0].session("kr", now).phase == "closed"  # 가짜 시계 12-04 20:00 KST
    assert f[SessionFeed][0].session("us", now).phase == "pre"  # 06:00 ET
    lim = f[LimitsFeed][0].limits(KR)
    assert lim.upper > lim.lower
    assert f[FxFeed][0].rate("USDKRW").at.tzinfo == timezone.utc


# ---- 글자 경계 (D97·D115) -----------------------------------------------------------------

FORBIDDEN = ("orders", "conditional-orders", "X-Tossinvest-Account", "/accounts", "/holdings", "/transactions",
             "buying-power", "sellable-quantity", "commissions",
             "sectors/rankings", "/etfs", "rankings/investor-trading")  # D128: 섹터 순위·ETF, 투자자 순위 (D93·D126)


def test_no_account_or_order_paths_anywhere_in_app():
    for path in sorted(p for p in APP_DIR.rglob("*") if p.is_file() and p.suffix in (".py", ".json", ".yaml", ".md")):
        text = path.read_text("utf-8")
        assert not [w for w in FORBIDDEN if w in text], path


def test_no_sector_summary_in_toss_package():
    """D128: 섹터 한 줄 요약(summary)은 읽지도 않는다."""
    for p in sorted((APP_DIR / "providers" / "toss").rglob("*.py")):
        assert "summary" not in p.read_text("utf-8"), p


def _rel(p):
    return p.relative_to(APP_DIR).as_posix()


def test_httpx_import_only_in_http():
    users = []
    for p in PY_FILES:
        for node in ast.walk(ast.parse(p.read_text("utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            if any(n.split(".")[0] == "httpx" for n in names):
                users.append(_rel(p))
    assert sorted(set(users)) == ["providers/http.py"]


def test_toss_words_only_in_toss_package():
    for word in ("tossinvest.com", "TOSS_CLIENT_SECRET"):
        users = sorted({_rel(p) for p in PY_FILES if word in p.read_text("utf-8")})
        assert users and all(u.startswith("providers/toss/") for u in users), (word, users)


def test_route_only_in_client_files_and_get_except_token():
    for p in PY_FILES:
        if re.search(r"\bRoute\(", p.read_text("utf-8")) and _rel(p) != "providers/http.py":
            assert re.fullmatch(r"providers/[a-z]+/client\.py", _rel(p)), _rel(p)
    posts = [r for r in tc.ROUTES if r.method != "GET"]
    assert [(r.method, r.template) for r in posts] == [("POST", "/oauth2/token")]


def test_reveal_only_in_auth():
    users = sorted({_rel(p) for p in PY_FILES if ".reveal()" in p.read_text("utf-8")})
    assert users == ["providers/auth.py"]


def test_aware_parses_spec_times():
    assert aware("2026-03-25T09:30:00.123+09:00") == datetime(2026, 3, 25, 0, 30, 0, 123000, tzinfo=timezone.utc)
    # 3.10은 소수 초를 버리고, 3.11+는 그대로 읽는다 — 초 단위까지만 비교
    assert aware("2026-03-25T09:30:00.1+09:00").replace(microsecond=0) == datetime(2026, 3, 25, 0, 30, tzinfo=timezone.utc)
    assert aware("2026-03-25T00:00:00Z") == datetime(2026, 3, 25, tzinfo=timezone.utc)
    assert aware("2026-03-25T09:30:00") is None and aware(None) is None
