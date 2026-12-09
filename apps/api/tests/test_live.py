"""S11a~S11g 부가 패널 (D112): 가짜 모드 공식값(스펙 QA 3번) + 키 없음 + 토스 변환. 네트워크 없음.

가짜 시계 = 2026-12-04(금) 20:00 KST → 국내 장 마감, 미국 06:00 ET 프리마켓 (providers/fake).
"""
import json
from datetime import date, datetime, timezone
from decimal import Decimal

import httpx
import pytest

from app import board, listing, stocks
from app.providers.base import Ohlcv, Ref, RankingRow
from app.providers.cache import DailyFileCache
from app.providers.fake import FakeFeeds
from app.providers.registry import get_registry
from app.providers.toss.feeds import _amount_currency


def data(client, path, key):
    res = client.get(path)
    assert res.status_code == 200, res.text
    return res.json()[key]


# ---- S11a 지금 가격 ----------------------------------------------------------------------

def test_live_kr_closed(client):
    p = data(client, "/api/stocks/kr/005930/live", "live")
    assert (p["state"], p["source"], p["stale"]) == ("ok", "fake", False)
    d = p["data"]
    assert (d["price"], d["change"], d["change_pct"]) == (59500, 500, 0.85)
    assert d["at"] == "2026-12-04T15:30:00+09:00" and p["as_of"] == d["at"]
    assert d["prev"] == {"date": "2026-12-03", "close": 59000}
    assert d["session"]["phase"] == "closed" and d["session"]["day"] == "2026-12-04"
    assert d["bar"] == {"date": "2026-12-04", "open": 59000, "high": 60000, "low": 58500, "close": 59500,
                        "volume": 5000000}
    assert d["in_progress"] is False and d["decimals"] == 0


def test_live_us_premarket_no_time(client):
    d = data(client, "/api/stocks/us/AAPL/live", "live")["data"]
    assert (d["price"], d["change"], d["change_pct"], d["at"]) == (161.25, -1.25, -0.77, None)
    assert d["session"]["phase"] == "pre" and d["in_progress"] is True


def test_live_unknown_is_null_and_bad_market_422(client):
    assert data(client, "/api/stocks/kr/999999/live", "live") is None
    assert client.get("/api/stocks/jp/7203/live").status_code == 422


def test_live_not_connected_without_key_makes_no_call():
    """키 없음(토스 기본, 키 빈 값): 외부 호출 없이 not_connected."""
    reg = get_registry()
    for r in (Ref("kr", "005930"), Ref("us", "AAPL"), Ref("kr_index", "KS11"), Ref("fx", "USDKRW")):
        assert stocks.live(reg, r)["state"] == "not_connected"
    assert stocks.live(reg, Ref("us_index", "US500"))["state"] == "unsupported"


# ---- S11b 종목 정보 ----------------------------------------------------------------------

def test_info_kr(client):
    p = data(client, "/api/stocks/kr/005930/info", "info")
    assert p["state"] == "ok" and p["data"] == {
        "name_en": None, "kind": "stock", "leverage": None, "suspended": False, "listed_on": None,
        "shares": 5000000000, "limits": {"upper": 77350, "lower": 41650}, "notices": []}


def test_info_fake_etf_notice_suspended(client):
    etf = data(client, "/api/stocks/kr/122630/info", "info")["data"]
    assert (etf["kind"], etf["leverage"], etf["listed_on"]) == ("etf", 2.0, "2010-02-22")
    kakao = data(client, "/api/stocks/kr/035720/info", "info")["data"]
    assert kakao["notices"] == [{"code": "INVESTMENT_WARNING", "start": "2026-12-01", "end": None}]  # VI 뺌
    assert data(client, "/api/stocks/kr/247540/info", "info")["data"]["suspended"] is True


def test_info_us_no_limits(client):
    d = data(client, "/api/stocks/us/AAPL/info", "info")["data"]
    assert d["limits"] is None and d["name_en"] == "Apple Inc." and d["shares"] == 15000000000
    assert d["notices"] is None  # 가짜는 미국 지정 사항을 안 줌 = 칸 없음


def test_info_not_connected():
    reg = get_registry()
    src = listing.FakeListing()
    assert stocks.info(src, reg, "kr", "005930")["state"] == "not_connected"


# ---- S11c 차트 오늘 봉 ---------------------------------------------------------------------

def test_chart_last_bar_fake(client):
    s = data(client, "/api/stocks/kr/005930", "stock")
    assert s["chart"]["bars"][-1] == ["2026-12-04", 59000, 60000, 58500, 59500, 5000000]


def test_cache_drops_future_and_open_today(tmp_path):
    """토스 국내 마감 기준 20:00 KST: 19:00엔 오늘 봉 버림, 미국 데이마켓의 다음 영업일 봉도 버림."""
    def bar(d):
        return Ohlcv(d, Decimal(1), Decimal(1), Decimal(1), Decimal(1), 1)

    class Feed:
        def daily(self, ref, since):
            return [bar(date(2026, 12, 7)), bar(date(2026, 12, 8)), bar(date(2026, 12, 9))]

    at = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)  # 19:00 KST
    got = DailyFileCache(tmp_path, now=lambda: at).daily("toss", Feed(), Ref("kr", "005930"))
    assert [b.t for b in got] == [date(2026, 12, 7)]
    at2 = datetime(2026, 12, 8, 11, 30, tzinfo=timezone.utc)  # 20:30 KST
    got = DailyFileCache(tmp_path / "b", now=lambda: at2).daily("toss", Feed(), Ref("kr", "005930"))
    assert [b.t for b in got] == [date(2026, 12, 7), date(2026, 12, 8)]
    got = DailyFileCache(tmp_path / "c", now=lambda: at).daily("fdr", Feed(), Ref("kr", "005930"))
    assert [b.t for b in got] == [date(2026, 12, 7), date(2026, 12, 8)]  # FDR 국내 마감 기준 16:00 그대로


def test_cache_holds_429_only_for_retry_after(tmp_path):
    """받기 실패 60초 쉼은 일시 429까지 잡지 않음: 429는 Retry-After만큼만 (QA 반려 1)."""
    from app.providers.base import RateLimited, Unavailable

    calls = []

    class Limited:
        def daily(self, ref, since):
            calls.append(1)
            raise RateLimited("429", 0.0)

    cache = DailyFileCache(tmp_path, now=lambda: datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc))
    for _ in range(2):
        with pytest.raises(RateLimited):
            cache.daily("toss", Limited(), Ref("kr_index", "KS11"))
    assert len(calls) == 2  # 두 번째도 다시 부름

    class Down:
        def daily(self, ref, since):
            calls.append(1)
            raise Unavailable("down")

    calls.clear()
    with pytest.raises(Unavailable):
        cache.daily("toss", Down(), Ref("kr_index", "KQ11"))
    with pytest.raises(Unavailable):
        cache.daily("toss", Down(), Ref("kr_index", "KQ11"))
    assert len(calls) == 1  # 그 밖 실패는 60초 그대로


# ---- S11d 1일 차트 ------------------------------------------------------------------------

def test_minutes_fake_kr(client):
    s = data(client, "/api/stocks/kr/005930?range=1d", "stock")
    c = s["chart"]
    assert (c["state"], c["range"], c["interval"], c["day"], len(c["bars"])) == ("ok", "1d", "min", "2026-12-04", 390)
    assert c["bars"][0][0] == "2026-12-04T09:01:00+09:00" and c["bars"][0][4] == 59750
    assert c["bars"][-1][0] == "2026-12-04T15:30:00+09:00" and c["bars"][-1][4] == 59300
    assert (c["high"]["price"], c["low"]["price"]) == (59800, 59200)
    assert sum(b[5] for b in c["bars"]) == 1170000
    assert sum(b[4] for b in c["bars"][-5:]) / 5 == 59400  # 마지막 봉 이동평균 5
    assert s["last"]["close"] == 59500 and s["change"] == 500  # 머리는 일봉 그대로


@pytest.mark.parametrize("path", ["/api/stocks/us/AAPL?range=1d", "/api/market/KS11?range=1d",
                                  "/api/market/USDKRW?range=1d", "/api/market/US500?range=1d"])
def test_minutes_unsupported_in_fake(client, path):
    body = client.get(path).json()
    obj = body.get("stock") or body.get("index")
    assert obj["chart"]["state"] == "unsupported" and obj["chart"]["bars"] == []


# ---- S11e 시장 줄 --------------------------------------------------------------------------

def test_market_live_values(client):
    items = data(client, "/api/market/live?codes=KS11,USDKRW,US500,NOPE", "items")
    assert set(items) == {"KS11", "USDKRW", "US500"}
    ks = items["KS11"]["data"]
    assert (ks["price"], ks["change"], ks["change_pct"], ks["at"]) == (2625.0, -12.5, -0.47, None)
    assert ks["session"]["phase"] == "closed"
    fx = items["USDKRW"]["data"]
    assert (fx["price"], fx["change"], fx["change_pct"]) == (1337.5, -2.5, -0.19)
    assert fx["at"] == "2026-12-04T15:30:00+09:00" and fx["prev"] == {"date": "2026-12-03", "close": 1340.0}
    assert items["US500"]["state"] == "unsupported"


def test_market_items_carry_live(client):
    items = {i["code"]: i for i in data(client, "/api/market", "items")}
    assert items["KS11"]["live"]["data"]["price"] == 2625.0
    assert items["US500"]["live"]["state"] == "unsupported" and items["US500"]["last"]["date"] == "2026-12-03"


# ---- S11f 미국 표·한글 이름 -------------------------------------------------------------------

def test_search_us_has_english_name(client):
    rows = data(client, "/api/stocks/search?q=apple", "results")
    assert rows[0] == {"market": "us", "exchange": "NASDAQ", "code": "AAPL", "name": "애플", "name_en": "Apple Inc."}


def test_board_skips_etf_kind():
    assert not board.keep("kr", {"market": "kr", "exchange": "KOSPI", "code": "122630", "name": "x"}, 10, "etf")
    assert board.keep("us", {"market": "us", "exchange": "NYSE", "code": "O", "name": "x"}, 10, "reit")


def test_toss_us_amount_is_krw_when_ratio_large():
    def row(last, vol, amount):
        return RankingRow(1, Ref("us", "X"), Decimal(last), None, None, vol, Decimal(amount))
    assert _amount_currency([row("131.94", 12741684, "2229000975372")], "USD") == "KRW"
    assert _amount_currency([row("131.94", 100, "13194")], "USD") == "USD"
    assert _amount_currency([], "KRW") == "KRW"


def test_listing_fetch_fills_shares_and_english_name():
    feeds = FakeFeeds()

    class NoShares:
        def universe(self, market):
            return [b.__class__(b.ref, b.name, b.kind, b.common, b.segment, None, None) for b in feeds.universe(market)]

    rows = listing.feed_fetch(NoShares(), feeds)("us")
    aapl = next(r for r in rows if r["code"] == "AAPL")
    assert aapl["name_en"] == "Apple Inc." and aapl["shares"] is None  # 미국 발행주식수는 목록에 안 넣음(D84)
    kr = listing.feed_fetch(NoShares(), feeds)("kr")
    assert next(r for r in kr if r["code"] == "005930")["shares"] == 5000000000


# ---- S11g 투자자별 매매 ------------------------------------------------------------------------

def test_investors_fake(client):
    p = data(client, "/api/stocks/kr/005930/investors", "investors")
    rows = p["data"]["rows"]
    assert p["state"] == "ok" and len(rows) == 20
    assert rows[0] == {"date": "2026-12-04", "individual": None, "foreign": 750000, "institution": -850000,
                       "provisional": True, "foreign_rate": 50.0}
    assert (rows[1]["date"], rows[1]["individual"], rows[1]["foreign"], rows[1]["institution"]) == \
        ("2026-12-03", -800000, 400000, -480000)


def test_investors_us_unsupported(client):
    assert data(client, "/api/stocks/us/AAPL/investors", "investors")["state"] == "unsupported"


def test_us_minute_business_day():
    """미국 영업일 = 데이마켓(전날 20:00 ET)부터 애프터마켓(20:00 ET)까지."""
    from app.providers.toss.feeds import TossFeeds

    def kst(y, m, d, hh, mm):
        from zoneinfo import ZoneInfo
        return datetime(y, m, d, hh, mm, tzinfo=ZoneInfo("Asia/Seoul"))

    bd = TossFeeds.business_day
    assert bd("us", kst(2026, 12, 8, 10, 1)) == date(2026, 12, 8)  # 데이마켓 첫 봉 (ET 12-07 20:01)
    assert bd("us", kst(2026, 12, 9, 9, 50)) == date(2026, 12, 8)  # 애프터마켓 끝 (ET 12-08 19:50)
    assert bd("us", kst(2026, 12, 9, 10, 1)) == date(2026, 12, 9)
    assert bd("kr", kst(2026, 12, 8, 20, 0)) == date(2026, 12, 8)


# ---- S12c 상세 같은 값 (D122) + 가짜 장 중 (D127) ----------------------------------------

class Mono:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def open_client(client, mono):
    from app.main import app
    from app.providers.fake import FakeProvider
    from app.providers.registry import Registry

    prov = FakeProvider(session="open", mono=mono)
    reg = Registry({"fake": prov}, "fake", routes={}, now=prov.now)
    app.dependency_overrides[get_registry] = lambda: reg
    return reg


def test_live_tail_open_head_bar_minutes_agree(client, monkeypatch):
    """가짜 장 중 10:00 + 47초(k = 3): 현재가 = 59500 + 500·(3 − 2) = 60000 = 오늘 봉 종가 = 마지막 분봉 종가.
    tail = 09:58 → 09:58·09:59·10:00 봉(tail 봉 포함). 다른 날 tail → 그날 봉 전부."""
    from app.main import app

    mono = Mono()
    open_client(client, mono)
    try:
        mono.t = 47
        p = data(client, "/api/stocks/kr/005930/live?tail=2026-12-04T09:58:00%2B09:00", "live")
        d = p["data"]
        assert (d["price"], d["bar"]["close"], d["bar"]["high"], d["bar"]["volume"]) == (60000, 60000, 60000, 5_003_000)
        assert d["session"]["phase"] == "regular" and d["in_progress"] is True
        assert p["as_of"].startswith("2026-12-04T10:00:47")
        m = d["minutes"]
        assert (m["day"], m["today"]) == ("2026-12-04", True)
        assert [b[0] for b in m["bars"]] == ["2026-12-04T09:58:00+09:00", "2026-12-04T09:59:00+09:00",
                                             "2026-12-04T10:00:00+09:00"]
        assert m["bars"][-1][4] == d["price"]
        # 1일 화면 응답의 마지막 분봉 = 꼬리 마지막 봉, 머리는 일봉 그대로 + 오늘 봉(장 중)
        s = data(client, "/api/stocks/kr/005930?range=1d", "stock")
        assert s["chart"]["bars"][-1] == m["bars"][-1] and len(s["chart"]["bars"]) == 60
        whole = data(client, "/api/stocks/kr/005930/live?tail=2026-12-03T15:30:00%2B09:00", "live")["data"]["minutes"]
        assert len(whole["bars"]) == 60 and whole["bars"][0][0] == "2026-12-04T09:01:00+09:00"
        # tail 없음·시간대 없음 → minutes 없음(지금 값만)
        assert "minutes" not in data(client, "/api/stocks/kr/005930/live", "live")["data"]
        assert "minutes" not in data(client, "/api/stocks/kr/005930/live?tail=2026-12-04T09:58:00", "live")["data"]
    finally:
        app.dependency_overrides.clear()


def test_live_tail_unsupported_minutes_is_null(client):
    """미국 분봉이 없는 가짜 모드: minutes null, 지금 값은 그대로."""
    d = data(client, "/api/stocks/us/AAPL/live?tail=2026-12-04T09:58:00%2B09:00", "live")["data"]
    assert d["minutes"] is None and d["price"] == 161.25


def test_chart_today_is_last_daily_bar(client):
    """D122: 주·월 끝 묶음을 고칠 몫 = 묶음에 들어간 마지막 일봉."""
    for q in ("range=1y&interval=w", "range=1y&interval=m", "range=1y"):
        s = data(client, f"/api/stocks/kr/005930?{q}", "stock")
        assert s["chart"]["today_bar"] == ["2026-12-04", 59000, 60000, 58500, 59500, 5000000]


def test_live_closed_second_call_makes_no_provider_call(client):
    """D128 장 밖: 가짜 기본 시계(국내 장 마감)에서 /live 두 번째 호출의 공급자 호출 0."""
    from app.main import app
    from app.providers.fake import FakeProvider
    from app.providers.registry import Registry

    class Count(FakeFeeds):
        n = 0

        def quotes(self, refs):
            Count.n += 1
            return super().quotes(refs)

        def daily(self, ref, since):
            Count.n += 1
            return super().daily(ref, since)

    prov = FakeProvider()
    prov._feeds = Count()
    reg = Registry({"fake": prov}, "fake", routes={}, now=prov.now)
    app.dependency_overrides[get_registry] = lambda: reg
    try:
        data(client, "/api/stocks/kr/005930/live", "live")
        n = Count.n
        assert n > 0
        data(client, "/api/stocks/kr/005930/live", "live")
        assert Count.n == n
    finally:
        app.dependency_overrides.clear()
