"""종목 메인 표 (S10b·S11, docs/steps/S10b.arch.md, D93~D101·D111). 네트워크 없음.
토스 연결(인증·HTTP·경로)은 test_providers.py."""
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from app import board
from app.providers import registry
from app.listing import FakeListing
from app.providers.base import RankingFeed, Ranking, RankingRow, Ref
from app.providers.fake import FakeFeeds, FakeProvider
from app.providers.registry import Registry, get_registry

APP_DIR = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture(autouse=True)
def _fresh_cache():
    board.clear_cache()
    yield
    board.clear_cache()


def codes(res):
    return [r["code"] for r in res["rows"]]


# ---- 가짜 모드: 정렬 5개 = 픽스처 계산 (D99) ----------------------------------------

@pytest.mark.parametrize("sort, expected", [
    ("amount", ["000660", "005930", "035720", "035420", "068270", "051910", "247540"]),
    ("volume", ["035720", "005930", "000660", "035420", "068270", "247540", "051910"]),  # 900,000 동률 → 코드 순
    ("gainers", ["051910", "247540", "068270", "005930"]),
    ("losers", ["035720", "000660", "035420"]),
    ("cap", ["005930", "000660", "068270", "035420", "051910", "035720"]),  # 247540은 상장주식수 없음
])
def test_fake_sorts(client, sort, expected):
    res = client.get("/api/board", params={"market": "kr", "sort": sort}).json()
    assert res["state"] == "ok" and res["stale"] is False
    assert res["as_of"] == "2026-12-04T15:30:00+09:00"
    assert codes(res) == expected
    assert [r["rank"] for r in res["rows"]] == list(range(1, len(expected) + 1))


def test_fake_values_and_filters(client):
    res = client.get("/api/board", params={"sort": "amount"}).json()
    assert res["currency"] == "KRW" and res["decimals"] == 0 and res["experience"] == "beginner"
    first = res["rows"][1]
    assert first == {"rank": 2, "code": "005930", "name": "삼성전자", "exchange": "KOSPI", "price": 59500,
                     "change_pct": 0.85, "volume": 5000000, "amount": 297500000000,
                     "market_cap": 5_000_000_000 * 59500}
    eco = next(r for r in res["rows"] if r["code"] == "247540")
    assert eco["market_cap"] is None
    # 거르기: 우선주 005935, 목록에 없음 069500, 스팩 439990, 거래량 0 263750
    all_codes = {c for s in board.SORTS for c in codes(client.get("/api/board", params={"sort": s}).json())}
    assert not all_codes & {"005935", "069500", "439990", "263750"}


def test_gainers_losers_signs(client):
    up = client.get("/api/board", params={"sort": "gainers"}).json()["rows"]
    down = client.get("/api/board", params={"sort": "losers"}).json()["rows"]
    assert all(r["change_pct"] > 0 for r in up) and all(r["change_pct"] < 0 for r in down)
    assert [r["change_pct"] for r in up] == sorted((r["change_pct"] for r in up), reverse=True)
    assert [r["change_pct"] for r in down] == sorted(r["change_pct"] for r in down)


def test_fake_us_is_unavailable_path(client, tmp_path, monkeypatch):
    """D99 실패 경로: 테스트 전용 픽스처(board.us 없음)."""
    from app.providers import fake

    data = json.loads(fake.FIXTURE_PATH.read_text("utf-8"))
    del data["board"]["us"]
    path = tmp_path / "fake_no_us.json"
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    monkeypatch.setattr(fake, "FIXTURE_PATH", path)
    registry.reset()
    res = client.get("/api/board", params={"market": "us"}).json()
    assert res["state"] == "unavailable" and res["rows"] == [] and res["currency"] == "USD"


def test_fake_us_board_sorted_by_formula(client):
    """S11f 가짜 미국 표: board.us 손계산 순서, 금액 USD, 기준 시각 없음, 장 상태 프리마켓."""
    res = client.get("/api/board", params={"market": "us"}).json()
    assert res["state"] == "ok" and res["as_of"] is None and res["amount_currency"] == "USD"
    assert [r["code"] for r in res["rows"]] == ["MSFT", "BRK-B", "IBM", "AAPL", "NVDA"]
    assert res["rows"][0]["name"] == "마이크로소프트" and res["rows"][0]["amount"] == 16750000000.0
    assert res["session"]["phase"] == "pre"
    up = client.get("/api/board", params={"market": "us", "sort": "gainers"}).json()["rows"]
    assert [(r["code"], r["change_pct"]) for r in up] == [("MSFT", 0.75)]
    down = client.get("/api/board", params={"market": "us", "sort": "losers"}).json()["rows"]
    assert [r["code"] for r in down] == ["NVDA", "BRK-B", "AAPL", "IBM"]


def test_bad_params_422(client):
    assert client.get("/api/board", params={"sort": "popular"}).status_code == 422
    assert client.get("/api/board", params={"market": "jp"}).status_code == 422


def test_not_connected_without_keys(monkeypatch):
    """실제 모드 + 키 없음 → not_connected, 토스 객체가 HTTP를 만들지 않음(외부 호출 0)."""
    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    reg = get_registry()
    assert reg.providers["toss"].connected() is False
    res = board.view(FakeListing(), reg, "kr", "amount")
    assert res["state"] == "not_connected" and res["rows"] == []


def test_fdr_provider_board_is_not_connected(monkeypatch):
    """MARKET_DATA_PROVIDER=fdr → 순위를 주는 곳이 없음 → 표 자리는 not_connected(기존 모양 유지, D112)."""
    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "fdr")
    reg = get_registry()
    assert "toss" not in reg.providers
    assert board.view(FakeListing(), reg, "kr", "volume")["state"] == "not_connected"


def test_cache_ttl_and_stale(client, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(board, "_now", lambda: clock[0])
    calls = []
    real = board._ranked

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(board, "_ranked", counting)
    client.get("/api/board")
    client.get("/api/board")
    assert len(calls) == 1
    clock[0] += 31
    client.get("/api/board")
    assert len(calls) == 1  # 가짜 기본 시계 = 국내 장 마감 → 다음 상태 바뀔 때까지(최대 1시간) 캐시 (D121)
    clock[0] += 3600

    def boom(*a, **k):
        raise RuntimeError("down")

    monkeypatch.setattr(board, "_ranked", boom)
    res = client.get("/api/board").json()
    assert res["state"] == "ok" and res["stale"] is True and len(res["rows"]) == 7
    board.clear_cache()
    assert client.get("/api/board").json()["state"] == "unavailable"


# ---- 미리보기 (D101) --------------------------------------------------------------

class SpyFeeds(FakeFeeds):
    def __init__(self):
        super().__init__()
        self.calls = []

    def daily(self, ref, since):
        self.calls.append(ref.code)
        return super().daily(ref, since)


class SpyProvider(FakeProvider):
    def __init__(self):
        super().__init__()
        self._feeds = SpyFeeds()


def spy_registry():
    spy = SpyProvider()
    return spy._feeds, Registry({"fake": spy}, "fake", routes={}, now=spy.now)


def test_preview_only_for_codes_in_table(client):
    from app.main import app

    calls, reg = spy_registry()
    app.dependency_overrides[get_registry] = lambda: reg
    try:
        assert client.get("/api/board/preview", params={"code": "005930"}).json() == {"preview": None}
        assert calls.calls == []  # 표를 아직 안 불렀으면 외부 호출 0
        client.get("/api/board", params={"sort": "amount"})
        assert sorted(calls.calls) == sorted(codes(client.get("/api/board", params={"sort": "amount"}).json()))
        calls.calls.clear()  # 표 행 전날 종가는 행마다 1번 (D134), 다시 불러도 0
        for code in ("005935", "AAPL", "999999", "../x"):
            assert client.get("/api/board/preview", params={"code": code}).json() == {"preview": None}
        assert calls.calls == []
        p = client.get("/api/board/preview", params={"code": "005930"}).json()["preview"]
        assert set(calls.calls) == {"005930"}  # 일봉 + 지금 가격(최근 봉, 10초 메모리)
        assert p["code"] == "005930" and p["name"] == "삼성전자" and p["decimals"] == 0 and p["currency"] == "KRW"
        assert p["bars"][-1] == ["2026-12-04", 59000, 60000, 58500, 59500]
        assert p["bars"][0][0] >= "2026-09-04" and len(p["bars"][0]) == 5
        # S12d (D123): 상세 머리와 같은 값. 가짜 1일 범위 58,500~60,000, 현재가 59,500
        bar = p["live"]["data"]["bar"]
        assert (bar["low"], bar["high"], p["live"]["data"]["price"]) == (58500, 60000, 59500)
        assert p["shares"] == 5_000_000_000
        assert p["amount"] == {"value": 297_500_000_000, "date": "2026-12-04"}
        head = client.get("/api/stocks/kr/005930").json()["stock"]
        assert p["w52"] == head["w52"]
        assert client.get("/api/stocks/kr/005930/info").json()["info"]["data"]["shares"] == p["shares"]
    finally:
        app.dependency_overrides.clear()


# ---- 실제 쪽 조립(가짜 토스 클라이언트) ---------------------------------------------

class StubRanking:
    def __init__(self, rows, ranked_at=datetime(2026, 12, 8, 1, 23, tzinfo=timezone.utc)):
        self.result = Ranking(ranked_at, "KRW", rows)

    def ranking(self, market, kind):
        return self.result


def item(rank, symbol, last, base, volume=100, amount=1000, rate=None):
    return RankingRow(rank, Ref("kr", symbol), Decimal(str(last)), Decimal(str(base)),
                      None if rate is None else Decimal(str(rate)), volume, Decimal(amount))


def ranked(feed, sort):
    reg = Registry({"fake": FakeProvider()}, "fake", routes={})
    return board._ranked(reg, "fake", feed, FakeListing(), "kr", sort)


def test_ranked_filters_and_renumbers():
    items = [
        item(1, "005935", 46400, 46800),  # 우선주
        item(2, "069500", 35000, 34800),  # 목록에 없음
        item(3, "439990", 2050, 2000),  # 스팩
        item(4, "263750", 40000, 40000, volume=0),  # 거래정지
        item(5, "005930", 59500, 59000, rate="0.0085"),
        item(6, "000660", 99900, 100800, rate="-0.0089"),
    ]
    res = ranked(StubRanking(items), "amount")
    assert [(r["rank"], r["code"]) for r in res["rows"]] == [(1, "005930"), (2, "000660")]
    assert res["rows"][0]["change_pct"] == 0.85 and res["rows"][1]["change_pct"] == -0.89
    assert res["rows"][0]["market_cap"] == 5_000_000_000 * 59500
    assert res["as_of"] == "2026-12-08T10:23:00+09:00"  # UTC로 받아도 현지 시각으로


def test_ranked_keeps_20_rows():
    items = [item(i + 1, "005930", 100, 100) for i in range(30)]
    assert len(ranked(StubRanking(items), "volume")["rows"]) == 20


def test_empty_rankings_ok_with_no_rows():
    res = ranked(StubRanking([], ranked_at=None), "gainers")
    assert res["state"] == "ok" and res["rows"] == [] and res["as_of"] is None


def test_cap_order_is_shares_times_price():
    assert [c for c, *_ in board.cap_order([("A", 10, 5), ("B", 2, 30), ("C", 50, 1), ("D", 5, 10)])] == ["B", "A", "C", "D"]


def test_gitignore_and_env_example():
    root = APP_DIR.parents[2]
    ignore = (root / ".gitignore").read_text()
    assert "apps/api/data/toss/" in ignore and ".env" in ignore.split()
    example = (APP_DIR.parent / ".env.example").read_text()
    assert re.findall(r"^(\w+)=", example, re.M) == ["MARKET_DATA_PROVIDER", "TOSS_BASE_URL", "TOSS_CLIENT_ID",
                                                     "TOSS_CLIENT_SECRET"]
    assert re.findall(r"^(TOSS_CLIENT_\w+)=(.*)$", example, re.M) == [("TOSS_CLIENT_ID", ""), ("TOSS_CLIENT_SECRET", "")]


def test_fixture_board_note_matches():
    data = json.loads((APP_DIR.parent / "fixtures" / "fake_stocks.json").read_text("utf-8"))
    assert len(data["board"]["us"]) == 5 and len(data["board"]["kr"]) == 11 and data["board"]["as_of_us"] is None


# ---- 상세 머리 거래대금 (S10c, D102) ---------------------------------------------------

def test_stock_amount_from_board_cache(client):
    assert client.get("/api/stocks/kr/005930").json()["stock"]["amount"] is None  # 표 캐시 없음 → null
    client.get("/api/board", params={"sort": "amount"})
    stock = client.get("/api/stocks/kr/005930").json()["stock"]
    assert stock["last"]["date"] == "2026-12-04"
    assert stock["amount"] == {"value": 297500000000, "date": "2026-12-04"}  # 표 행 값과 같음
    assert client.get("/api/stocks/us/AAPL").json()["stock"]["amount"] is None
    assert client.get("/api/market/KS11").json()["index"].get("amount") is None


def test_stock_amount_hidden_when_dates_differ(client, monkeypatch):
    client.get("/api/board", params={"sort": "amount"})
    key = ("fake", "fake", "kr", "amount")
    board._CACHE[key].data["as_of"] = "2026-12-05T10:00:00+09:00"  # 장중 다음 날 값
    assert client.get("/api/stocks/kr/005930").json()["stock"]["amount"] is None
    board._CACHE[key].data["as_of"] = "2026-12-04T06:00:00Z"  # UTC로 와도 현지(KST) 날짜로 비교
    assert client.get("/api/stocks/kr/005930").json()["stock"]["amount"]["value"] == 297500000000


def test_stock_amount_makes_no_ranking_call(monkeypatch, client):
    calls = []
    real = FakeFeeds.ranking
    monkeypatch.setattr(FakeFeeds, "ranking", lambda self, *a: calls.append(a) or real(self, *a))
    client.get("/api/stocks/kr/005930")
    assert calls == []


# ---- S12b 표 갱신 (D121) + 가짜 장 중 (D127) ------------------------------------------

class Mono:
    """가짜 장 중 경과 시계(테스트가 움직임)."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def open_registry():
    mono = Mono()
    prov = FakeProvider(session="open", mono=mono)
    return mono, prov, Registry({"fake": prov}, "fake", routes={}, now=prov.now)


def test_fake_open_clock_and_board_formula():
    """가짜 장 중: 끝 날 10:00 KST + 경과, 틱 k = ⌊경과/15⌋. 005930 last' = 59500 + 500·((k mod 5) − 2),
    거래량 + 1000k, 거래대금 + 1000k·59500, 등락률 = last' 기준."""
    mono, prov, reg = open_registry()
    assert prov.now() == datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc)  # 10:00 KST
    for elapsed, k in ((0, 0), (14.9, 0), (15, 1), (47, 3), (75, 5)):
        mono.t = elapsed
        board.clear_cache()
        res = board.view(FakeListing(), reg, "kr", "amount")
        row = next(r for r in res["rows"] if r["code"] == "005930")
        last = 59500 + 500 * (k % 5 - 2)
        assert row["price"] == last
        assert row["volume"] == 5_000_000 + 1000 * k
        assert row["amount"] == 297_500_000_000 + 1000 * k * 59500
        assert row["change_pct"] == float((Decimal(last - 59000) / 59000 * 100).quantize(Decimal("0.01")))
        assert res["session"]["phase"] == "regular"
        assert res["as_of"].startswith("2026-12-04T10:0")
    # 거래량 0(거래정지) 행은 그대로 빠짐, 미국(이 시계로 20:00 ET 장 마감)은 값 그대로
    us = board.view(FakeListing(), reg, "us", "amount")
    assert us["session"]["phase"] == "closed"
    assert next(r for r in us["rows"] if r["code"] == "AAPL")["price"] == 161.25


def test_board_ttl_open_10s_cap_30s_closed_until_change(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(board, "_now", lambda: clock[0])
    mono, _, reg = open_registry()
    calls = []
    real_ranked, real_cap = board._ranked, board._cap
    monkeypatch.setattr(board, "_ranked", lambda *a, **k: (calls.append(a[-1]), real_ranked(*a, **k))[1])
    monkeypatch.setattr(board, "_cap", lambda *a, **k: (calls.append("cap"), real_cap(*a, **k))[1])
    board.view(FakeListing(), reg, "kr", "amount")
    board.view(FakeListing(), reg, "kr", "cap")
    clock[0] += 9.9
    board.view(FakeListing(), reg, "kr", "amount")
    assert calls == ["amount", "cap"]  # 10초 안은 캐시
    clock[0] += 0.2
    board.view(FakeListing(), reg, "kr", "amount")
    board.view(FakeListing(), reg, "kr", "cap")
    assert calls == ["amount", "cap", "amount"]  # 시가총액 탭은 30초
    clock[0] += 20
    board.view(FakeListing(), reg, "kr", "cap")
    assert calls[-1] == "cap"
    assert board.ttl_for(reg, "fake", "us", "amount") == 3600.0  # 미국 장 마감(다음 04:00 ET까지 8시간 → 최대 1시간)


def test_board_closed_second_call_makes_no_provider_call(client):
    """D128 장 밖: 가짜 기본 시계(국내 장 마감)에서 표 두 번째 호출의 공급자 호출 0."""
    from app.main import app

    class Count(FakeFeeds):
        n = 0

        def ranking(self, market, kind):
            Count.n += 1
            return super().ranking(market, kind)

    prov = FakeProvider()
    prov._feeds = Count()
    reg = Registry({"fake": prov}, "fake", routes={}, now=prov.now)
    app.dependency_overrides[get_registry] = lambda: reg
    try:
        client.get("/api/board")
        client.get("/api/board")
        assert Count.n == 1
    finally:
        app.dependency_overrides.clear()


fake_tz = __import__("zoneinfo").ZoneInfo("Asia/Seoul")


def test_fake_session_switch_needs_fake_mode(monkeypatch):
    """D127·D128: AUTOTRADE_FAKE_SESSION=open + 가짜 아닌 모드 → 시작 실패, 이상한 값 → 시작 실패."""
    from app.providers import config

    monkeypatch.setenv("AUTOTRADE_FAKE_SESSION", "open")
    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    with pytest.raises(config.ConfigError):
        registry.check_config()
    monkeypatch.setenv("AUTOTRADE_PRICES", "fake")
    registry.check_config()
    assert get_registry().providers["fake"]._feeds.clock is not None
    assert get_registry().now().astimezone(fake_tz).strftime("%Y-%m-%d %H") == "2026-12-04 10"
    monkeypatch.setenv("AUTOTRADE_FAKE_SESSION", "closed")
    with pytest.raises(config.ConfigError):
        registry.check_config()


def test_fake_session_does_not_touch_backtest_prices(monkeypatch):
    """D127: 스위치를 켜도 백테스트 시세(prices.FakePrices)는 같다(가짜 공급자 시계를 모름)."""
    from app import prices

    monkeypatch.setenv("AUTOTRADE_PRICES", "fake")
    before = prices.FakePrices().closes("kr", ["005930"], "2025-01-01", "2025-12-31")
    monkeypatch.setenv("AUTOTRADE_FAKE_SESSION", "open")
    registry.check_config()
    after = prices.FakePrices().closes("kr", ["005930"], "2025-01-01", "2025-12-31")
    assert before == after
    src = (APP_DIR / "prices.py").read_text("utf-8") + (APP_DIR / "backtest.py").read_text("utf-8")
    assert "FAKE_SESSION" not in src and not re.search(r"from \.providers|providers\.fake", src)


# ---- S12d 미리보기 채우기 (D123) ------------------------------------------------------

def test_preview_us_values_and_open_session_moves_with_head(client):
    """미국: 통화 USD, 발행주식수 = 종목 정보, 지금 가격 패널 = 상세 /live와 같은 캐시 값. 가짜 장 중 국내는 /live와 같은 값."""
    from app.main import app

    client.get("/api/board", params={"market": "us"})
    p = client.get("/api/board/preview", params={"market": "us", "code": "AAPL"}).json()["preview"]
    live = client.get("/api/stocks/us/AAPL/live").json()["live"]
    assert p["currency"] == "USD" and p["live"] == live
    assert p["shares"] == client.get("/api/stocks/us/AAPL/info").json()["info"]["data"]["shares"]

    mono, _, reg = open_registry()
    app.dependency_overrides[get_registry] = lambda: reg
    try:
        mono.t = 47  # k = 3 → 60,000
        client.get("/api/board")
        p = client.get("/api/board/preview", params={"code": "005930"}).json()["preview"]
        assert p["live"]["data"]["price"] == 60000 and p["live"]["data"]["bar"]["high"] == 60000
        assert p["live"] == client.get("/api/stocks/kr/005930/live").json()["live"]
        assert p["bars"][-1][4] == 60000  # 3개월 봉 끝 = 오늘 봉
    finally:
        app.dependency_overrides.clear()


def test_preview_not_in_table_makes_no_info_or_quote_call(client):
    """표에 없는 코드: 종목 정보·현재가·일봉 호출 0."""
    from app.main import app

    class Count(FakeFeeds):
        n = 0

        def info(self, refs):
            Count.n += 1
            return super().info(refs)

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
        client.get("/api/board")
        n = Count.n
        for code in ("005935", "AAPL", "999999"):
            assert client.get("/api/board/preview", params={"code": code}).json() == {"preview": None}
        assert Count.n == n
    finally:
        app.dependency_overrides.clear()


# ---- 국내 등락률 = 전날 정규장 종가 대비 (D134) ---------------------------------------------

class NxtFeeds(SpyFeeds):
    """순위 기준가를 정규장 종가와 다르게(NXT 포함 전날 마지막 체결가 흉내). 미국은 기준가 = 종가."""

    def __init__(self):
        super().__init__()
        self.kr = [item(1, "005930", 59500, 59300, rate="0.0034"), item(2, "000660", 99900, 101500, rate="-0.0158")]
        self.fail = set()

    def ranking(self, market, kind):
        if market == "us":
            return super().ranking(market, kind)
        return Ranking(datetime(2026, 12, 4, 6, 0, tzinfo=timezone.utc), "KRW", list(self.kr))

    def daily(self, ref, since):
        if ref.code in self.fail:
            from app.providers.base import Unavailable
            self.calls.append(ref.code)
            raise Unavailable("down")
        return super().daily(ref, since)


def nxt_registry(daily_cache=None):
    prov = SpyProvider()
    prov._feeds = NxtFeeds()
    return prov._feeds, Registry({"fake": prov}, "fake", routes={}, daily_cache=daily_cache, now=prov.now)


def test_kr_pct_uses_prev_regular_close_same_as_detail(monkeypatch):
    """표 등락률 = 상세 머리(live)와 같은 함수·같은 값. 순위 기준가(59,300·101,500)는 안 씀, 순서는 순위 그대로."""
    from app import stocks

    feeds, reg = nxt_registry()
    used = []
    real = stocks.prev_close
    monkeypatch.setattr(stocks, "prev_close", lambda *a: used.append(a[2].code) or real(*a))
    res = board.view(FakeListing(), reg, "kr", "amount")
    assert codes(res) == ["005930", "000660"] and res["pending"] is False
    assert sorted(used) == ["000660", "005930"]
    for r in res["rows"]:
        live = stocks.live(reg, Ref("kr", r["code"]))["data"]
        assert r["change_pct"] == live["change_pct"]
    assert res["rows"][0]["change_pct"] == 0.85  # 59,500 vs 정규장 종가 59,000 (순위 값 0.34 아님)


def test_kr_prev_cached_for_the_day_new_row_only_once():
    feeds, reg = nxt_registry()
    board.view(FakeListing(), reg, "kr", "amount")
    assert sorted(feeds.calls) == ["000660", "005930"]
    feeds.calls.clear()
    for sort in ("volume", "gainers", "losers"):  # 다른 탭·같은 날 → 외부 일봉 호출 0
        board.view(FakeListing(), reg, "kr", sort)
    assert feeds.calls == []
    feeds.kr.append(item(3, "035720", 41000, 41200, rate="-0.0049"))  # 새 행만 1번
    board._CACHE.clear()
    res = board.view(FakeListing(), reg, "kr", "amount")
    assert feeds.calls == ["035720"] and res["pending"] is False
    feeds.calls.clear()
    board._CACHE.clear()
    board.view(FakeListing(), reg, "kr", "amount")
    assert feeds.calls == []


def test_kr_prev_from_fresh_file_cache_no_external_call(tmp_path):
    """완성 일봉 파일 캐시가 신선하면 그 파일에서(외부 호출 0, 상세 일봉과 같은 파일)."""
    from app.providers.cache import DailyFileCache

    prov_now = SpyProvider().now
    cache = DailyFileCache(tmp_path, now=prov_now)
    feeds, reg = nxt_registry(cache)
    for code in ("005930", "000660"):
        reg.display_daily(Ref("kr", code))  # 상세가 먼저 열려 파일이 생김
    feeds.calls.clear()
    res = board.view(FakeListing(), reg, "kr", "amount")
    assert feeds.calls == [] and res["rows"][0]["change_pct"] == 0.85


def test_kr_prev_missing_is_null_not_ranking_value(monkeypatch):
    """못 받은 행은 순위 값을 섞지 않고 null + pending. 60초 안엔 다시 안 부르고, 그 뒤 다시."""
    clock = [1000.0]
    monkeypatch.setattr(board, "_now", lambda: clock[0])
    feeds, reg = nxt_registry()
    feeds.fail.add("000660")
    res = board.view(FakeListing(), reg, "kr", "amount")
    assert [r["change_pct"] for r in res["rows"]] == [0.85, None] and res["pending"] is True
    feeds.calls.clear()
    res = board.view(FakeListing(), reg, "kr", "amount")
    assert feeds.calls == [] and res["rows"][1]["change_pct"] is None
    feeds.fail.clear()
    clock[0] += 61
    res = board.view(FakeListing(), reg, "kr", "amount")
    assert feeds.calls == ["000660"] and res["pending"] is False and res["rows"][1]["change_pct"] is not None


def test_us_pct_also_from_prev_close():
    """미국도 같은 규칙: 순위 기준가가 종가와 0.01 다른 종목이 있음(실호출 SPCX 135.12 vs 135.13)."""
    from app import stocks

    feeds, reg = nxt_registry()
    res = board.view(FakeListing(), reg, "us", "amount")
    assert res["state"] == "ok" and res["pending"] is False and sorted(feeds.calls) == sorted(codes(res))
    for r in res["rows"]:
        assert r["change_pct"] == stocks.live(reg, Ref("us", r["code"]))["data"]["change_pct"]
