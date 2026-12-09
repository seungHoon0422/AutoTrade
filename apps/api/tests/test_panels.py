"""S12e 호가·체결(D124), S12f 일별 동향(D125) 상세 패널. 가짜 공식값 + 토스 변환(가짜 transport) + 키 없음. 네트워크 없음.

가짜 기본 시계 = 2026-12-04(금) 20:00 KST → 국내 장 마감. 가짜 장 중 = 10:00 KST + 경과(D127).
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app import listing, stocks
from app.providers.base import DepthFeed, Ref, Unavailable, Unsupported
from app.providers.fake import FakeFeeds, FakeProvider
from app.providers.registry import Registry, get_registry
from app.providers.toss import client as tc

from test_providers import Server, feeds

KR = Ref("kr", "005930")
US = Ref("us", "AAPL")


def data(client, path, key):
    res = client.get(path)
    assert res.status_code == 200, res.text
    return res.json()[key]


class Mono:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def use(reg):
    from app.main import app

    app.dependency_overrides[get_registry] = lambda: reg


def done():
    from app.main import app

    app.dependency_overrides.clear()


# ---- S12e 호가·체결 -------------------------------------------------------------------------

def test_book_fake_closed_formula(client):
    """가짜 장 마감(k = 0, last' = 59,500, step 500): 매도 60,000~62,000 잔량 100·i, 매수 59,500~57,500 잔량 100·i + 10,
    체결 10건 15:30:00부터 3초씩, 가격 59,500 / 59,000 번갈아, 수량 10·(j+1). 기준 시각 = 표 기준 시각."""
    p = data(client, "/api/stocks/kr/005930/book", "book")
    assert (p["state"], p["source"], p["stale"]) == ("ok", "fake", False)
    d = p["data"]
    assert d["at"] == "2026-12-04T15:30:00+09:00" and p["as_of"] == d["at"]
    assert d["asks"] == [{"price": 60000 + 500 * i, "volume": 100 * (i + 1)} for i in range(5)]
    assert d["bids"] == [{"price": 59500 - 500 * i, "volume": 100 * (i + 1) + 10} for i in range(5)]
    assert d["trades"][:2] == [{"at": "2026-12-04T15:30:00+09:00", "price": 59500, "volume": 10},
                               {"at": "2026-12-04T15:29:57+09:00", "price": 59000, "volume": 20}]
    assert len(d["trades"]) == 10 and d["session"]["phase"] == "closed" and d["decimals"] == 0
    # 서버는 잔량 합계·비율을 내지 않는다
    assert set(d) == {"at", "asks", "bids", "trades", "session", "decimals"}


def test_book_us_fake_no_time_and_unknown_null(client):
    d = data(client, "/api/stocks/us/AAPL/book", "book")["data"]
    assert d["at"] is None and d["asks"][0] == {"price": 162.5, "volume": 100}  # 161.25 + 1.25
    assert data(client, "/api/stocks/kr/999999/book", "book") is None
    assert client.get("/api/stocks/jp/7203/book").status_code == 422


def test_book_open_clock_moves(client):
    """가짜 장 중 47초(k = 3): last' = 60,000, 매도 잔량 100i + 10·(3 mod 3) = 100i, 매수 잔량 100i + 10·(4 mod 3) = 100i + 10."""
    mono = Mono()
    prov = FakeProvider(session="open", mono=mono)
    use(Registry({"fake": prov}, "fake", routes={}, now=prov.now))
    try:
        mono.t = 47
        d = data(client, "/api/stocks/kr/005930/book", "book")["data"]
        assert d["asks"][0] == {"price": 60500, "volume": 100} and d["bids"][0] == {"price": 60000, "volume": 110}
        assert d["at"].startswith("2026-12-04T10:00:47") and d["session"]["phase"] == "regular"
        assert d["trades"][1]["at"].startswith("2026-12-04T10:00:44") and d["trades"][1]["price"] == 59500
    finally:
        done()


def test_book_closed_second_call_makes_no_provider_call(client):
    """D128 장 밖: 가짜 기본 시계(국내 장 마감)에서 /book 두 번째 호출의 공급자 호출 0."""

    class Count(FakeFeeds):
        n = 0

        def book(self, ref):
            Count.n += 1
            return super().book(ref)

        def ticks(self, ref, count):
            Count.n += 1
            return super().ticks(ref, count)

    prov = FakeProvider()
    prov._feeds = Count()
    use(Registry({"fake": prov}, "fake", routes={}, now=prov.now))
    try:
        data(client, "/api/stocks/kr/005930/book", "book")
        assert Count.n == 2
        data(client, "/api/stocks/kr/005930/book", "book")
        assert Count.n == 2
    finally:
        done()


def test_book_trades_fail_alone_and_book_fail_stale(client):
    class Flaky(FakeFeeds):
        fail_book = False

        def ticks(self, ref, count):
            raise Unavailable("x")

        def book(self, ref):
            if Flaky.fail_book:
                raise Unavailable("x")
            return super().book(ref)

    prov = FakeProvider()
    prov._feeds = Flaky()
    reg = Registry({"fake": prov}, "fake", routes={}, now=prov.now)
    use(reg)
    try:
        p = data(client, "/api/stocks/kr/005930/book", "book")
        assert p["state"] == "ok" and p["data"]["trades"] is None and len(p["data"]["asks"]) == 5
        stocks._MEM[("book", "fake", "fake", KR)] = (0.0, p)  # 만료
        Flaky.fail_book = True
        again = data(client, "/api/stocks/kr/005930/book", "book")
        assert again["stale"] is True and again["data"] == p["data"]
        stocks.clear_cache()
        assert data(client, "/api/stocks/kr/005930/book", "book")["state"] == "unavailable"
    finally:
        done()


def test_book_not_connected_without_key_makes_no_call():
    reg = get_registry()  # 토스 기본, 키 없음
    src = listing.FakeListing()
    assert stocks.book(src, reg, "kr", "005930")["state"] == "not_connected"
    assert stocks.book(src, reg, "us", "AAPL")["state"] == "not_connected"


ORDERBOOK = {"result": {"timestamp": "2026-12-09T11:35:03.000+09:00", "currency": "KRW",
                        "asks": [{"price": "182700", "volume": "9604"}, {"price": "182800", "volume": "30715"}],
                        "bids": [{"price": "182600", "volume": "776"}, {"price": "182500", "volume": "17434"}]}}
TRADES = {"result": [{"price": "352.35", "volume": "0.5", "timestamp": "2026-12-09T11:34:39.000+09:00", "currency": "USD"},
                     {"price": "352.53", "volume": "10", "timestamp": "2026-12-09T11:34:09.000+09:00", "currency": "USD"}]}


def test_toss_book_and_ticks_convert(tmp_path):
    """토스 응답(2026-12-09 실호출 모양) → Decimal·aware 시각·응답 순서. count는 50까지로 자름. 미국도 같은 경로."""
    server = Server({tc.ORDERBOOK: ORDERBOOK, tc.TRADES: TRADES})
    f = feeds(tmp_path, server)
    b = f.book(KR)
    assert b.at == datetime(2026, 12, 9, 2, 35, 3, tzinfo=timezone.utc) and b.currency == "KRW"
    assert [(x.price, x.volume) for x in b.asks] == [(Decimal("182700"), Decimal("9604")), (Decimal("182800"), Decimal("30715"))]
    assert [x.price for x in b.bids] == [Decimal("182600"), Decimal("182500")]
    t = f.ticks(US, 200)
    assert [(x.price, x.volume) for x in t] == [(Decimal("352.35"), Decimal("0.5")), (Decimal("352.53"), Decimal("10"))]
    trade_req = [r for r in server.requests if r.url.path == tc.TRADES][0]
    assert trade_req.url.params["count"] == "50" and trade_req.url.params["symbol"] == "AAPL"
    with pytest.raises(Unsupported):
        f.book(Ref("kr_index", "KS11"))
    assert f.http._routes[("GET", tc.ORDERBOOK)].group == f.http._routes[("GET", tc.PRICES)].group == "MARKET_DATA"


def test_toss_book_null_timestamp_and_bad_shape(tmp_path):
    body = {"result": {"timestamp": None, "currency": "USD", "asks": [], "bids": [{"price": "1.5", "volume": "2"}]}}
    f = feeds(tmp_path, Server({tc.ORDERBOOK: body, tc.TRADES: {"result": [{"price": "1", "volume": "1"}]}}))
    b = f.book(US)
    assert b.at is None and b.asks == [] and b.bids[0].price == Decimal("1.5")
    with pytest.raises(Unavailable):
        f.ticks(US, 20)  # 체결 시각 없음 = 모양 틀림


def test_toss_and_fake_offer_depth_kr_us():
    from app.providers.toss.feeds import TossProvider

    for prov in (FakeProvider(), TossProvider(None)):
        assert prov.feeds()[DepthFeed][1] == frozenset({"kr", "us"})


def test_book_us_decimal_volume_and_rounding(client):
    assert stocks._qty(Decimal("12")) == 12 and isinstance(stocks._qty(Decimal("12.000")), int)
    assert stocks._qty(Decimal("0.5")) == 0.5


# ---- S12f 일별 동향 4종 -----------------------------------------------------------------------

def test_activity_fake_formula_and_provisional(client):
    """가짜(005930 거래량 v = 1,000,000 × (1 + (i mod 5)), 끝 날 12-04 = 국내 오늘 → 잠정). 비율 ×100 소수 2자리."""
    a = data(client, "/api/stocks/kr/005930/activity", "activity")
    assert set(a) == {"program", "short", "credit", "lending"}
    assert all(p["state"] == "ok" and p["source"] == "fake" for p in a.values())
    prog = a["program"]["data"]["rows"]
    assert len(prog) == 20 and prog[0]["date"] == "2026-12-04" and prog[0]["provisional"] is True
    assert prog[0] == {"date": "2026-12-04", "provisional": True, "arb_buy": 250000, "arb_sell": 200000, "arb_net": 50000,
                       "non_buy": 1000000, "non_sell": 1250000, "non_net": -250000}
    assert prog[1]["arb_sell"] == 160100 and prog[1]["provisional"] is False
    short = a["short"]["data"]["rows"]
    assert short[0] == {"date": "2026-12-03", "provisional": False, "volume": 80000, "amount": 4720000000,
                        "volume_rate": 2.0, "amount_rate": 2.0}
    assert short[1]["volume_rate"] is None and short[1]["amount_rate"] is None  # 분모 없는 날
    credit = a["credit"]["data"]["rows"]
    assert credit[0]["margin"] == {"new": 400000, "repaid": 333333, "balance": 12000000, "balance_rate": 0.27,
                                   "supply_rate": 9.66}
    assert credit[3]["stock_loan"] is None and credit[3]["margin"] is not None  # 한쪽만 있는 날
    lend = a["lending"]["data"]["rows"]
    assert lend[0] == {"date": "2026-12-03", "provisional": False, "executed": 1000000, "repaid": 800000,
                       "balance": 64000000, "balance_amount": 3776000000000}
    # 합계·평균·요약 칸 없음
    assert all(set(p["data"]) == {"rows"} for p in a.values())


def test_activity_us_unsupported_without_provider_call(client):
    class Count(FakeFeeds):
        n = 0

        def program(self, ref, count):
            Count.n += 1
            return super().program(ref, count)

    prov = FakeProvider()
    prov._feeds = Count()
    use(Registry({"fake": prov}, "fake", routes={}, now=prov.now))
    try:
        a = data(client, "/api/stocks/us/AAPL/activity", "activity")
        assert {p["state"] for p in a.values()} == {"unsupported"} and Count.n == 0
        assert data(client, "/api/stocks/kr/999999/activity", "activity") is None
        data(client, "/api/stocks/kr/005930/activity", "activity")
        data(client, "/api/stocks/kr/005930/activity", "activity")
        assert Count.n == 1  # 1시간 캐시
    finally:
        done()


def test_activity_one_kind_fails_alone(client):
    class Flaky(FakeFeeds):
        def lending(self, ref, count):
            raise Unavailable("x")

    prov = FakeProvider()
    prov._feeds = Flaky()
    use(Registry({"fake": prov}, "fake", routes={}, now=prov.now))
    try:
        a = data(client, "/api/stocks/kr/005930/activity", "activity")
        assert a["lending"]["state"] == "unavailable" and a["program"]["state"] == "ok"
    finally:
        done()


def test_activity_not_connected_without_key():
    a = stocks.activity(listing.FakeListing(), get_registry(), "kr", "005930")
    assert {p["state"] for p in a.values()} == {"not_connected"}


PROGRAM = {"result": {"nextUntil": None, "records": [
    {"date": "2026-12-09", "arbitrage": {"buyVolume": "105856", "sellVolume": "38226", "netBuyVolume": "67630"},
     "nonArbitrage": {"buyVolume": "1073300", "sellVolume": "884905", "netBuyVolume": "188395"}}]}}
SHORT = {"result": {"nextUntil": None, "records": [
    {"date": "2026-12-08", "updatedAt": "2026-12-08T20:14:00.000+09:00", "shortSellingVolume": "97790",
     "shortSellingAmount": "18079690000", "shortSellingVolumeRate": "0.00787", "shortSellingAmountRate": "0.0079"},
    {"date": "2026-12-07", "updatedAt": "2026-12-07T20:13:58.000+09:00", "shortSellingVolume": "174696",
     "shortSellingAmount": "32508001550", "shortSellingVolumeRate": None, "shortSellingAmountRate": None}]}}
CREDIT = {"result": {"nextUntil": None, "records": [
    {"date": "2026-12-08", "marginLoan": {"newQuantity": "2534500", "returnQuantity": "2352625",
                                         "balanceQuantity": "16334279", "balanceRate": "0.0027", "tradingRate": "0.0966"},
     "stockLoan": None}]}}
LENDING = {"result": {"nextUntil": None, "records": [
    {"date": "2026-12-08", "executionQuantity": "2293544", "repaymentQuantity": "1182435",
     "balanceQuantity": "83144609", "balanceAmount": "15548041883000"}]}}


def test_toss_activity_convert_and_us_no_call(tmp_path):
    """토스 응답(2026-12-09 실호출 모양) → 도메인. 미국은 부르기 전에 Unsupported(요청 0). 한 페이지 count=20."""
    server = Server({"/api/v1/stocks/005930/program-trades": PROGRAM, "/api/v1/stocks/005930/short-selling": SHORT,
                     "/api/v1/stocks/005930/credit-trades": CREDIT, "/api/v1/stocks/005930/securities-lending": LENDING})
    f = feeds(tmp_path, server)
    p = f.program(KR, 20)
    assert len(p) == 1 and (p[0].arb_net, p[0].non_buy, p[0].non_net) == (67630, 1073300, 188395)
    s = f.short_selling(KR, 20)
    assert s[0].volume_rate == Decimal("0.00787") and s[1].volume_rate is None and s[0].amount == 18079690000
    c = f.credit(KR, 20)
    assert c[0].margin.balance == 16334279 and c[0].margin.supply_rate == Decimal("0.0966") and c[0].stock_loan is None
    lend = f.lending(KR, 20)
    assert (lend[0].executed, lend[0].balance_amount) == (2293544, 15548041883000)
    req = [r for r in server.requests if r.url.path.endswith("program-trades")]
    assert len(req) == 1 and req[0].url.params["count"] == "20"  # 한 페이지, nextUntil 없으면 끝
    n = len(server.requests)
    for call in (f.program, f.short_selling, f.credit, f.lending):
        with pytest.raises(Unsupported):
            call(US, 20)
    assert len(server.requests) == n
    for t in (tc.PROGRAM_TRADES, tc.SHORT_SELLING, tc.CREDIT_TRADES, tc.SECURITIES_LENDING):
        assert f.http._routes[("GET", t)].group == "STOCK_TRADING_TREND"
