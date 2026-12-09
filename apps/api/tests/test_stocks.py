"""종목 검색·종목 화면 (S7a·S7b, docs/steps/S7a.arch.md, D67~D76). 네트워크 없음."""
import ast
import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import chart, listing, prices, stocks
from app.listing import FileListing, ListingUnavailable
from app.main import app
from app.providers.base import DailyFeed, ProviderError, Ref
from app.providers.cache import DailyFileCache
from app.providers.fake import FIXTURE_PATH, FakeFeeds, FakeProvider, dates
from app.providers.fdr import candles as fdr_candles
from app.providers.fdr.candles import FdrDaily
from app.providers.fdr.listing import kr_rows, us_rows
from app.providers.registry import Registry, get_registry

PriceError = ProviderError  # 옛 테스트 이름: 표시용 시세 실패 = 중립 예외 (S11)


class FdrQuotes:
    """테스트용 묶음: 일봉 파일 캐시 + FDR 받기 + 응답 직전 반올림 (옛 prices.FdrQuotes와 같은 결과를 확인)."""

    DEC = {"kr": 0, "us": 2, "kr_index": 2, "us_index": 2, "fx": 2}

    def __init__(self, cache_dir, fetch, now=None, timeout_s=10):
        kw = {} if now is None else {"now": now}
        self.cache = DailyFileCache(cache_dir, timeout_s=timeout_s, **kw)
        self.feed = FdrDaily(fetch=fetch, **kw)

    def daily(self, ref):
        return chart.candles(self.cache.daily("fdr", self.feed, ref), self.DEC[ref.scope])

APP_DIR = Path(__file__).resolve().parents[1] / "app"
US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}
KR_BEGINNER = {"experience": "beginner", "risk": "conservative", "market": "kr"}


# ---- 검색 (D69) ---------------------------------------------------------------

@pytest.mark.parametrize("q, names", [
    ("삼성", ["삼성전자", "삼성전자우"]),
    ("005930", ["삼성전자"]),
    ("00", ["삼성전자", "삼성전자우", "SK하이닉스"]),  # 코드 앞부분, 같은 칸은 이름 길이
    ("AAPL", ["애플"]),
    ("aapl", ["애플"]),
    ("apple", ["애플", "애플 호스피탈리티 리츠"]),  # 영문 이름으로도 (S11f)
    ("brk-b", ["버크셔 해서웨이 B"]),
    ("BRKB", ["버크셔 해서웨이 B"]),
    ("ＡＡＰＬ", ["애플"]),  # NFKC
    ("애플", ["애플", "애플 호스피탈리티 리츠"]),  # 한글 이름 (S11f)
    ("", []),
    ("   ", []),
])
def test_search(client, q, names):
    res = client.get("/api/stocks/search", params={"q": q})
    assert res.status_code == 200
    assert [r["name"] for r in res.json()["results"]] == names


def test_search_shape_and_length(client):
    row = client.get("/api/stocks/search", params={"q": "005930"}).json()["results"][0]
    assert row == {"market": "kr", "exchange": "KOSPI", "code": "005930", "name": "삼성전자"}
    assert client.get("/api/stocks/search").json() == {"results": []}
    assert client.get("/api/stocks/search", params={"q": "a" * 40}).status_code == 200
    assert client.get("/api/stocks/search", params={"q": "a" * 41}).status_code == 422


def test_search_order_code_before_name():
    class Src:
        name = "t"

        def rows(self, market):
            if market == "us":
                return [{"market": "us", "exchange": "NYSE", "code": "XAB", "name": "AB Corp"},
                        {"market": "us", "exchange": "NYSE", "code": "AB", "name": "Zed"},
                        {"market": "us", "exchange": "NYSE", "code": "ABC", "name": "Q"},
                        {"market": "us", "exchange": "NYSE", "code": "Z", "name": "Foo AB"}]
            return []

    assert [r["code"] for r in listing.search(Src(), "ab")] == ["AB", "ABC", "XAB", "Z"]
    assert len(listing.search(type("S", (), {"name": "t", "rows": lambda self, m: [
        {"market": m, "exchange": "KOSPI", "code": f"{i:06d}", "name": "가"} for i in range(30)]})(), "0")) == 20


def _override(source):
    app.dependency_overrides[listing.listing_source] = lambda: source


@pytest.fixture
def no_listing(tmp_path):
    src = FileListing(tmp_path / "listings", fetch=lambda m: (_ for _ in ()).throw(OSError("offline")))
    _override(src)
    yield src
    app.dependency_overrides.pop(listing.listing_source, None)


def test_listing_unavailable_503(client, no_listing):
    res = client.get("/api/stocks/search", params={"q": "삼성"})
    assert res.status_code == 503
    assert res.json() == {"detail": "listing_unavailable"}
    res = client.get("/api/stocks/kr/005930")
    assert res.status_code == 503
    assert res.json() == {"detail": "listing_unavailable"}


# ---- 종목 머리 (D70·D73·D81) ---------------------------------------------------

def _ref(code, market="kr"):
    """가짜 시세 공식을 테스트 쪽에서 따로 계산 (arch 9절). [(날짜, 시, 고, 저, 종, 거래량)]"""
    data = json.loads(FIXTURE_PATH.read_text("utf-8"))
    q = next(s for s in data["stocks"] if s["code"] == code)["quote"]
    out, prev = [], None
    for i, day in enumerate(dates(data["end"])):
        c = q["base"] + q["step"] * abs((i + q["phase"]) % 40 - 20)
        o = c if prev is None else prev
        out.append((day, o, max(o, c) + q["step"], min(o, c) - q["step"], c,
                    q["volume"] * (1 + (i + q["phase"]) % 5)))
        prev = c
    return out


def test_head_005930_up(client):
    stock = client.get("/api/stocks/kr/005930").json()["stock"]
    assert {k: stock[k] for k in ("market", "exchange", "code", "name", "currency", "decimals")} == {
        "market": "kr", "exchange": "KOSPI", "code": "005930", "name": "삼성전자", "currency": "KRW", "decimals": 0}
    assert stock["last"] == {"date": "2026-12-04", "open": 59000, "high": 60000, "low": 58500, "close": 59500,
                             "volume": 5000000}
    assert stock["prev"] == {"date": "2026-12-03", "close": 59000}
    assert (stock["change"], stock["change_pct"]) == (500, 0.85)
    assert stock["shares"] == 5_000_000_000
    assert stock["market_cap"] == 5_000_000_000 * 59500
    assert stock["experience"] == "beginner"


def test_head_aapl_down(client):
    """fake_stocks.json phase: 005930 마지막 날 상승, AAPL 마지막 날 하락 (arch 6절)."""
    stock = client.get("/api/stocks/us/AAPL").json()["stock"]
    assert stock["currency"] == "USD" and stock["decimals"] == 2
    assert stock["last"] == {"date": "2026-12-04", "open": 162.5, "high": 163.75, "low": 160.0, "close": 161.25,
                             "volume": 20000000}
    assert stock["prev"] == {"date": "2026-12-03", "close": 162.5}
    assert (stock["change"], stock["change_pct"]) == (-1.25, -0.77)
    assert stock["shares"] is None and stock["market_cap"] is None


def test_market_cap_hidden_without_shares(client):
    stock = client.get("/api/stocks/kr/247540").json()["stock"]
    assert stock["shares"] is None and stock["market_cap"] is None
    assert stock["last"]["close"] > 0


def test_w52_by_high_low(client):
    stock = client.get("/api/stocks/kr/005930").json()["stock"]
    ref = [b for b in _ref("005930") if b[0] >= "2025-12-04"]
    hi = max(ref, key=lambda b: (b[2], -ref.index(b)))
    lo = min(ref, key=lambda b: (b[3], ref.index(b)))
    assert stock["w52"] == {"high": {"date": hi[0], "price": hi[2]}, "low": {"date": lo[0], "price": lo[3]}}
    assert stock["w52"] == {"high": {"date": "2026-01-05", "price": 60500},
                            "low": {"date": "2025-12-08", "price": 49500}}


def test_days_table(client):
    days = client.get("/api/stocks/kr/005930").json()["stock"]["days"]
    assert len(days) == 20
    assert days[0] == {"date": "2026-12-04", "open": 59000, "high": 60000, "low": 58500, "close": 59500,
                       "volume": 5000000, "change": 500, "change_pct": 0.85}
    assert (days[-1]["date"], days[-1]["close"], days[-1]["change"], days[-1]["change_pct"]) == (
        "2026-11-09", 50000, -500, -0.99)
    ref = _ref("005930")[-20:][::-1]
    assert [(d["date"], d["open"], d["high"], d["low"], d["close"], d["volume"]) for d in days] == ref


def test_prices_unavailable_carries_basics(client):
    res = client.get("/api/stocks/us/APLE")
    assert res.status_code == 503
    assert res.json() == {"detail": "prices_unavailable",
                          "stock": {"market": "us", "exchange": "NYSE", "code": "APLE",
                                    "name": "애플 호스피탈리티 리츠"}}


@pytest.mark.parametrize("path", ["/api/stocks/kr/999999", "/api/stocks/kr/abc", "/api/stocks/us/aapl",
                                  "/api/stocks/us/BRK.B", "/api/stocks/kr/0059300"])
def test_unknown_or_bad_format_is_null(client, path):
    res = client.get(path)
    assert res.status_code == 200
    assert res.json() == {"stock": None}


def test_market_and_range_validation(client):
    assert client.get("/api/stocks/jp/AAPL").status_code == 422
    assert client.get("/api/stocks/kr/005930", params={"range": "2y"}).status_code == 422
    assert client.get("/api/stocks/kr/005930", params={"interval": "x"}).status_code == 422
    ch = client.get("/api/stocks/kr/005930").json()["stock"]["chart"]
    assert (ch["range"], ch["interval"]) == ("1y", "d")


@pytest.mark.parametrize("rng, interval, ok", [
    ("1m", "d", True), ("6m", "d", True), ("3y", "d", True),
    ("1m", "w", False), ("3m", "w", True), ("5y", "w", True),
    ("1m", "m", False), ("3m", "m", False), ("6m", "m", False), ("1y", "m", True), ("5y", "m", True),
])
def test_range_interval_combinations(client, rng, interval, ok):
    res = client.get("/api/stocks/kr/005930", params={"range": rng, "interval": interval})
    assert res.status_code == (200 if ok else 422)


def test_not_listed_code_never_reaches_quotes(client):
    """목록에 있는 코드만 시세 호출 (D76): 목록 밖 코드로는 외부 호출도 캐시 파일도 없다."""
    calls = []

    class Spy(FakeFeeds):
        def daily(self, ref, since):
            calls.append(ref.code)
            return super().daily(ref, since)

    prov = FakeProvider()
    prov._feeds = Spy()
    app.dependency_overrides[get_registry] = lambda: Registry({"fake": prov}, "fake", routes={}, now=prov.now)
    try:
        client.get("/api/stocks/kr/999999")
        client.get("/api/stocks/us/ZZZZ")
        client.get("/api/stocks/kr/abc")
        assert calls == []
        client.get("/api/stocks/kr/005930")
        assert calls == ["005930"]
    finally:
        app.dependency_overrides.pop(get_registry, None)


# ---- 차트 (S7b·S9a, D73·D81·D82) -----------------------------------------------

@pytest.mark.parametrize("market, code, rng, n, first, high, low, change, pct", [
    ("kr", "005930", "1m", 23, ("2026-11-04", 51500), ("2026-12-04", 60000), ("2026-11-09", 49500), 8000, 15.53),
    ("kr", "005930", "3m", 66, ("2026-09-04", 53000), ("2026-10-12", 60500), ("2026-09-14", 49500), 6500, 12.26),
    ("kr", "005930", "6m", 132, ("2026-06-04", 54000), ("2026-06-22", 60500), ("2026-07-20", 49500), 5500, 10.19),
    ("kr", "005930", "1y", 262, ("2025-12-04", 51000), ("2026-01-05", 60500), ("2025-12-08", 49500), 8500, 16.67),
    ("kr", "005930", "3y", 785, ("2023-12-04", 52500), ("2024-01-08", 60500), ("2023-12-11", 49500), 7000, 13.33),
    ("kr", "005930", "5y", 1305, ("2021-12-06", 52500), ("2022-01-10", 60500), ("2021-12-13", 49500), 7000, 13.33),
    ("kr", "035720", "1y", 262, ("2025-12-04", 33900), ("2025-12-15", 36300), ("2026-01-12", 29700), -2100, -6.19),
    ("us", "BRK-B", "1m", 23, ("2026-11-04", 377.0), ("2026-11-19", 413.0), ("2026-11-04", 371.0), 0.0, 0.0),
])
def test_chart_values(client, market, code, rng, n, first, high, low, change, pct):
    stock = client.get(f"/api/stocks/{market}/{code}", params={"range": rng}).json()["stock"]
    ch = stock["chart"]
    assert ch["range"] == rng and ch["interval"] == "d"
    shown = ch["bars"][ch["from"]:]
    assert len(shown) == n
    assert ch["bars"][ch["from"] - 1][0] < first[0] if ch["from"] else True
    assert shown[0][0] == first[0] and shown[0][4] == first[1]
    assert ch["first"] == {"date": first[0], "close": first[1]}
    assert ch["last"] == {"date": "2026-12-04", "close": stock["last"]["close"]}
    assert ch["high"] == {"date": high[0], "price": high[1]}  # 고가 기준, 같은 값이면 이른 날짜
    assert ch["low"] == {"date": low[0], "price": low[1]}  # 저가 기준
    assert (ch["change"], ch["change_pct"]) == (change, pct)


def test_chart_bars_are_whole_cache(client):
    """지표 여유 봉: bars는 캐시 첫날부터 전부 (D82). 기간을 바꿔도 bars는 같고 from만 바뀐다."""
    a = client.get("/api/stocks/kr/005930", params={"range": "1m"}).json()["stock"]["chart"]
    b = client.get("/api/stocks/kr/005930", params={"range": "5y"}).json()["stock"]["chart"]
    assert a["bars"] == b["bars"]
    assert len(a["bars"]) == 1320
    assert [tuple(x) for x in a["bars"]] == _ref("005930")
    assert a["from"] == 1320 - 23 and b["from"] == 1320 - 1305


def test_weekly_and_monthly_groups(client):
    """스펙 QA 2: 주·월봉 묶기 (005930 1년)."""
    ref = {b[0]: b for b in _ref("005930")}
    w = client.get("/api/stocks/kr/005930", params={"interval": "w"}).json()["stock"]["chart"]
    last, before = w["bars"][-1], w["bars"][-2]
    assert last[0] == "2026-11-30" and last[4] == 59500
    assert before[0] == "2026-11-23" and before[4] == 57000
    week = [ref[d] for d in ("2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04")]
    assert last == ["2026-11-30", week[0][1], max(b[2] for b in week), min(b[3] for b in week), week[-1][4],
                    sum(b[5] for b in week)]
    assert w["bars"][w["from"]][0] >= "2025-12-04" and w["bars"][w["from"] - 1][0] < "2025-12-04"

    m = client.get("/api/stocks/kr/005930", params={"interval": "m"}).json()["stock"]["chart"]
    dec, nov = m["bars"][-1], m["bars"][-2]
    assert dec[0] == "2026-12-01" and dec[4] == 59500
    assert nov[0] == "2026-11-02" and nov[4] == 57500
    month = [b for d, b in ref.items() if d.startswith("2026-11")]
    assert nov == ["2026-11-02", month[0][1], max(b[2] for b in month), min(b[3] for b in month), month[-1][4],
                   sum(b[5] for b in month)]
    # 기간·52주 통계는 봉 단위와 무관 (일봉)
    d = client.get("/api/stocks/kr/005930").json()["stock"]
    mm = client.get("/api/stocks/kr/005930", params={"interval": "m"}).json()["stock"]
    for k in ("first", "last", "high", "low", "change", "change_pct"):
        assert d["chart"][k] == mm["chart"][k]
    assert d["w52"] == mm["w52"] and d["days"] == mm["days"]


def test_group_rules():
    daily = [("2026-01-30", 10, 12, 9, 11, 100), ("2026-02-02", 11, 15, 10, 14, None),
             ("2026-02-03", 14, 14, 7, 8, 50), ("2026-02-09", 8, 9, 8, 9, None)]
    assert chart.group(daily, "w") == [("2026-01-30", 10, 12, 9, 11, 100), ("2026-02-02", 11, 15, 7, 8, 50),
                                       ("2026-02-09", 8, 9, 8, 9, None)]
    assert chart.group(daily, "m") == [("2026-01-30", 10, 12, 9, 11, 100), ("2026-02-02", 11, 15, 7, 9, 50)]
    assert chart.group(daily, "d") == daily
    # ISO 주: 2025-12-29(월)~2026-01-02(금)는 한 주
    assert len(chart.group([("2025-12-31", 1, 1, 1, 1, 1), ("2026-01-02", 1, 1, 1, 1, 1)], "w")) == 1


def test_range_change_keeps_head(client):
    heads = []
    for rng in ("1m", "3m", "6m", "1y", "3y", "5y"):
        s = client.get("/api/stocks/kr/005930", params={"range": rng}).json()["stock"]
        heads.append((s["last"], s["prev"], s["change"], s["change_pct"], s["w52"], s["days"]))
    assert len(set(json.dumps(h) for h in heads)) == 1


@pytest.mark.parametrize("last, months, start", [
    ("2026-12-04", 1, "2026-11-04"),
    ("2026-03-31", 1, "2026-02-28"),  # 말일 보정
    ("2024-02-29", 12, "2023-02-28"),
    ("2026-01-15", 3, "2025-10-15"),
    ("2026-12-04", 6, "2026-06-04"),
    ("2026-12-04", 36, "2023-12-04"),
    ("2026-12-04", 60, "2021-12-04"),
])
def test_range_start(last, months, start):
    assert chart.range_start(last, months) == start


def test_single_bar_view():
    v = chart.view(0, [("2026-12-04", 1000, 1000, 1000, 1000, 0)], "1y", "m")
    assert v["prev"] is None and v["change"] is None and v["change_pct"] is None
    ch = v["chart"]
    assert ch["bars"] == [["2026-12-04", 1000, 1000, 1000, 1000, 0]] and ch["from"] == 0
    assert ch["high"] == ch["low"] == {"date": "2026-12-04", "price": 1000}
    assert ch["first"] == ch["last"]
    assert (ch["change"], ch["change_pct"]) == (0, 0.0)
    assert v["days"] == [{"date": "2026-12-04", "open": 1000, "high": 1000, "low": 1000, "close": 1000,
                          "volume": 0, "change": None, "change_pct": None}]


# ---- 관계 줄 (S7b, D75) -------------------------------------------------------

def test_relation_none_without_agent(client):
    for path in ("/api/stocks/us/NVDA", "/api/stocks/kr/005930"):
        assert client.get(path).json()["stock"]["relation"] is None


def test_relation_us_after_run(client):
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    nvda = client.get("/api/stocks/us/NVDA").json()["stock"]["relation"]
    expected = [{"t": t, "date": tr["date"], "action": tr["action"]}
                for t, tr in enumerate(run["trades"]) if tr["code"] == "NVDA"]
    assert expected and expected[0]["action"] == "buy"
    assert nvda == {"candidate": True, "universe_as_of": "2025-01-02",
                    "run": {"id": run["id"], "period": run["period"], "trades": expected}}
    # 후보 아님(IBM), 다른 시장(삼성전자) → null
    assert client.get("/api/stocks/us/IBM").json()["stock"]["relation"] is None
    assert client.get("/api/stocks/kr/005930").json()["stock"]["relation"] is None
    # 후보지만 그 실행에 매매가 없으면 run null
    traded = {tr["code"] for tr in run["trades"]}
    for code in ("AAPL", "MSFT", "BRK-B"):
        rel = client.get(f"/api/stocks/us/{code}").json()["stock"]["relation"]
        assert rel["candidate"] is True
        assert (rel["run"] is not None) == (code in traded)


def test_relation_kr_before_run(client):
    client.post("/api/onboarding", json=KR_BEGINNER)
    assert client.get("/api/stocks/kr/005930").json()["stock"]["relation"] == {
        "candidate": True, "universe_as_of": "2025-01-02", "run": None}
    assert client.get("/api/stocks/kr/035720").json()["stock"]["relation"] is None
    assert client.get("/api/stocks/us/NVDA").json()["stock"]["relation"] is None


def test_relation_error_is_null(client, monkeypatch):
    client.post("/api/onboarding", json=US_EXPERT)

    def boom(*a, **k):
        raise RuntimeError("broken")

    monkeypatch.setattr(stocks, "relation", boom)
    res = client.get("/api/stocks/us/NVDA")
    assert res.status_code == 200
    assert res.json()["stock"]["relation"] is None
    assert res.json()["stock"]["last"]["close"] == 40.5


def test_experience_for_defaults(client):
    """화면 기본값용 경험: 에이전트 없으면 입문, 있으면 최신 버전 profile."""
    assert client.get("/api/stocks/kr/005930").json()["stock"]["experience"] == "beginner"
    client.post("/api/onboarding", json=US_EXPERT)
    assert client.get("/api/stocks/kr/005930").json()["stock"]["experience"] == "expert"


def test_shares_failure_hides_market_cap_only(client):
    class Broken(listing.FakeListing):
        def shares_of(self, market, code):
            raise RuntimeError("broken")

    _override(Broken())
    try:
        stock = client.get("/api/stocks/kr/005930").json()["stock"]
        assert stock["shares"] is None and stock["market_cap"] is None
        assert stock["last"]["close"] == 59500
    finally:
        app.dependency_overrides.pop(listing.listing_source, None)


# ---- 표시용 시세 캐시 (D71·D76·D79·D80) ---------------------------------------

# 2026-12-08 05:00 UTC = 14:00 KST(장 마감 전) = 00:00 ET
NOW = datetime(2026, 12, 8, 5, 0, tzinfo=timezone.utc)
RAW = [("2026-12-04", 59000.2, 60000.4, 58500.0, 59499.6, 1000.0),
       ("2026-12-07", 59500.0, 60500.0, 59000.0, 60000.4, 2000.0),
       ("2026-12-08", 60000.0, 61000.0, 60000.0, 61000.0, 3000.0)]
SAMSUNG = Ref("kr", "005930")
AAPL = Ref("us", "AAPL")


def _raw(*closes):
    return [(f"2026-12-0{4 + i}", c, c, c, c, 10.0) for i, c in enumerate(closes)]


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def _files(root):
    return sorted(p for p in root.rglob("*") if p.is_file()) if root.exists() else []


def test_quotes_cache_round_and_drop_intraday(tmp_path):
    calls = []

    def fetch(symbol, start, end):
        calls.append((symbol, start, end))
        return RAW

    q = FdrQuotes(tmp_path / "quotes", fetch=fetch, now=Clock(NOW))
    bars = q.daily(SAMSUNG)
    expected = [("2026-12-04", 59000, 60000, 58500, 59500, 1000), ("2026-12-07", 59500, 60500, 59000, 60000, 2000)]
    assert bars == expected  # 정수 반올림, 장중 오늘 봉 버림
    assert calls == [("005930", "2021-05-22", "2026-12-08")]  # 오늘 − 5년 − 200일 ~ 오늘 (D79)
    path = tmp_path / "quotes" / "fdr" / "kr" / "005930.json"
    assert _files(tmp_path / "quotes") == [path]
    data = json.loads(path.read_text())
    # 파일엔 받은 값 그대로(반올림은 응답 직전 한 곳, D108), 장중 오늘 봉은 없음
    assert data["format"] == 2 and data["bars"] == [list(b) for b in RAW[:2]]
    assert q.daily(SAMSUNG) == expected
    assert len(calls) == 1  # 신선하면 다시 안 부름


def test_quotes_old_format_file_is_refetched(tmp_path):
    """S7a 종가만 파일(format 없음)은 없는 것과 같다: 다시 받아 덮어씀 (D79). 미리 지우지 않는다."""
    path = tmp_path / "fdr" / "kr" / "005930.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"source": "fdr", "market": "kr", "code": "005930",
                                "fetched_at": "2026-12-08T04:00:00Z", "bars": [["2026-12-04", 59500]]}))
    calls = []

    def fetch(symbol, start, end):
        calls.append(symbol)
        return RAW[:1]

    q = FdrQuotes(tmp_path, fetch=fetch, now=Clock(NOW))
    assert q.daily(SAMSUNG) == [("2026-12-04", 59000, 60000, 58500, 59500, 1000)]
    assert calls == ["005930"]
    assert json.loads(path.read_text())["format"] == 2


def test_quotes_old_format_and_fetch_failure_is_price_error(tmp_path):
    path = tmp_path / "fdr" / "kr" / "005930.json"
    path.parent.mkdir(parents=True)
    old = json.dumps({"source": "fdr", "fetched_at": "2026-12-08T04:00:00Z", "bars": [["2026-12-04", 59500]]})
    path.write_text(old)
    q = FdrQuotes(tmp_path, fetch=lambda *a: (_ for _ in ()).throw(OSError("offline")), now=Clock(NOW))
    with pytest.raises(PriceError):
        q.daily(SAMSUNG)
    assert path.read_text() == old  # 지우지 않음


def test_quotes_stale_refetch_overwrites(tmp_path):
    clock = Clock(NOW)
    n = {"v": 0}

    def fetch(symbol, start, end):
        n["v"] += 1
        return _raw(100 + n["v"])

    q = FdrQuotes(tmp_path, fetch=fetch, now=clock)
    assert q.daily(SAMSUNG)[0][4] == 101
    clock.now = datetime(2026, 12, 8, 7, 30, tzinfo=timezone.utc)  # 16:30 KST: 마감 기준 지남
    assert q.daily(SAMSUNG)[0][4] == 102
    assert json.loads((tmp_path / "fdr" / "kr" / "005930.json").read_text())["bars"][0][4] == 102


def test_quotes_us_round_half_up(tmp_path):
    q = FdrQuotes(tmp_path, fetch=lambda c, s, e: [("2026-12-04", 1.005, 1.005, 1.005, 1.005, 10.4),
                                                  ("2026-12-07", 2.344, 2.344, 2.344, 2.344, 10.5)],
                  now=Clock(NOW))
    assert q.daily(AAPL) == [("2026-12-04", 1.01, 1.01, 1.01, 1.01, 10), ("2026-12-07", 2.34, 2.34, 2.34, 2.34, 11)]


def _candles(rows, decimals):
    """FDR 한 줄 → Ohlcv(공급자) → 응답 Candle(chart) — 옛 prices.candles와 같은 결과."""
    return chart.candles([fdr_candles._bar(r) for r in rows], decimals)


def test_candles_fix_ohl_and_volume():
    nan = float("nan")
    rows = _candles([("2026-12-01", 0.0, None, -1.0, 100.0, 5.0), ("2026-12-02", 105.0, 101.0, 99.0, 100.0, nan),
                     ("2026-12-03", nan, 120.0, 90.0, 110.0, 7.0)], 0)
    # 시·고·저 없음·0 이하 → 종가, 고 = max, 저 = min. 하루 NaN 거래량 → None
    assert rows == [("2026-12-01", 100, 100, 100, 100, 5), ("2026-12-02", 105, 105, 99, 100, None),
                    ("2026-12-03", 110, 120, 90, 110, 7)]
    # 거래량 열이 없거나 전부 0 → 전부 None
    assert [r[5] for r in _candles([("2026-12-01", 1, 1, 1, 1, 0.0), ("2026-12-02", 1, 1, 1, 1, 0.0)], 2)] == [None, None]
    assert [r[5] for r in _candles([("2026-12-01", 1, 1, 1, 1, None)], 2)] == [None]


def test_quotes_failure_returns_stale_then_waits(tmp_path):
    clock = Clock(NOW)
    calls = []
    ok = {"v": True}

    def fetch(symbol, start, end):
        calls.append(symbol)
        if not ok["v"]:
            raise OSError("offline")
        return _raw(100)

    q = FdrQuotes(tmp_path, fetch=fetch, now=clock)
    first = q.daily(SAMSUNG)
    ok["v"] = False
    clock.now = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)  # 다음 날 마감 뒤 → 낡음
    assert q.daily(SAMSUNG) == first  # 실패 → 낡은 파일 그대로
    assert q.daily(SAMSUNG) == first
    assert len(calls) == 2  # 실패 후 60초는 다시 안 부름


def test_quotes_failure_without_file_is_price_error(tmp_path):
    calls = []

    def fetch(symbol, start, end):
        calls.append(symbol)
        raise OSError("offline")

    q = FdrQuotes(tmp_path, fetch=fetch, now=Clock(NOW))
    with pytest.raises(PriceError):
        q.daily(AAPL)
    with pytest.raises(PriceError):
        q.daily(AAPL)
    assert calls == ["AAPL"]
    assert _files(tmp_path) == []


def test_quotes_timeout_is_price_error(tmp_path):
    release = threading.Event()

    def slow(symbol, start, end):
        release.wait(2)
        return _raw(1.0)

    q = FdrQuotes(tmp_path, fetch=slow, now=Clock(NOW), timeout_s=0.05)
    t0 = time.monotonic()
    with pytest.raises(PriceError):
        q.daily(AAPL)
    assert time.monotonic() - t0 < 1
    release.set()


def test_quotes_same_code_fetched_once_under_concurrency(tmp_path):
    calls = []

    def fetch(symbol, start, end):
        calls.append(symbol)
        time.sleep(0.05)
        return _raw(100)

    q = FdrQuotes(tmp_path, fetch=fetch, now=Clock(NOW))
    threads = [threading.Thread(target=q.daily, args=(SAMSUNG,)) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == ["005930"]


def test_fake_quotes_shape():
    bars = chart.candles(FakeFeeds().daily(SAMSUNG, datetime.min.date()), 0)
    assert len(bars) == 1320
    assert bars[-1] == ("2026-12-04", 59000, 60000, 58500, 59500, 5000000)
    assert bars == _ref("005930")
    assert bars[0][1] == bars[0][4]  # 첫날 시가 = 자기 종가
    assert all(datetime.fromisoformat(b[0]).weekday() < 5 for b in bars)
    assert all(b[3] <= min(b[1], b[4]) and b[2] >= max(b[1], b[4]) for b in bars)
    with pytest.raises(PriceError):
        FakeFeeds().daily(Ref("us", "APLE"), datetime.min.date())


# ---- 목록 캐시 (D67·D68) ------------------------------------------------------

def _kr(n):
    return [{"market": "kr", "exchange": "KOSPI", "code": f"{i:06d}", "name": f"종목{i}"} for i in range(n)]


def test_listing_missing_then_background_write(tmp_path):
    calls = []

    def fetch(market):
        calls.append(market)
        return _kr(2000)

    src = FileListing(tmp_path, fetch=fetch, now=Clock(NOW))
    with pytest.raises(ListingUnavailable):
        src.rows("kr")  # 기다리지 않는다
    for t in threading.enumerate():
        if t.name == "listing-kr":
            t.join(5)
    assert len(src.rows("kr")) == 2000
    assert calls == ["kr"]
    assert src.refresh_if_stale("kr") is None  # 오늘 받은 것 = 신선


def test_listing_below_floor_not_written(tmp_path):
    src = FileListing(tmp_path, fetch=lambda m: _kr(10), now=Clock(NOW))
    t = src.refresh_if_stale("kr")
    t.join(5)
    assert _files(tmp_path) == []
    assert src.refresh_if_stale("kr") is None  # 실패 후 10분 대기


def test_listing_stale_served_while_refreshing(tmp_path):
    clock = Clock(NOW)
    gate = threading.Event()
    n = {"v": 0}

    def fetch(market):
        n["v"] += 1
        if n["v"] > 1:
            gate.wait(5)
        return _kr(2000 + n["v"])

    src = FileListing(tmp_path, fetch=fetch, now=clock)
    src.refresh_if_stale("kr").join(5)
    clock.now = datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc)  # 다음 KST 날 → 낡음
    assert len(src.rows("kr")) == 2001  # 낡은 것을 바로 돌려준다
    gate.set()
    for t in threading.enumerate():
        if t.name == "listing-kr":
            t.join(5)
    assert len(src.rows("kr")) == 2002


def test_listing_normalize_rows():
    kr = kr_rows([
        {"Code": "005930", "Name": "삼성전자", "Market": "KOSPI"},
        {"Code": "0126Z0", "Name": "영숫자", "Market": "KOSDAQ GLOBAL"},
        {"Code": "123456", "Name": "코넥스", "Market": "KONEX"},
        {"Code": "12345", "Name": "짧음", "Market": "KOSPI"},
    ])
    assert [(r.ref.code, r.segment) for r in kr] == [("005930", "KOSPI"), ("0126Z0", "KOSDAQ")]
    us = us_rows([
        ("NASDAQ", [{"Symbol": "AAPL", "Name": "Apple Inc."}, {"Symbol": "AAPL", "Name": "dup"}]),
        ("NYSE", [{"Symbol": "BRK B", "Name": "Berkshire"}, {"Symbol": "BF.B", "Name": "Brown"},
                  {"Symbol": "TFIN PR", "Name": "Pref"}, {"Symbol": "AAPL", "Name": "dup2"}]),
    ])
    assert [(r.ref.code, r.segment, r.name) for r in us] == [
        ("AAPL", "NASDAQ", "Apple Inc."), ("BRK-B", "NYSE", "Berkshire"), ("BF-B", "NYSE", "Brown")]


def test_listing_shares_column_format2(tmp_path):
    rows = [listing.fetched(b) for b in kr_rows([
        {"Code": "005930", "Name": "삼성전자", "Market": "KOSPI", "Stocks": 5969782550},
        {"Code": "000001", "Name": "영", "Market": "KOSPI", "Stocks": 0},
        {"Code": "000002", "Name": "없음", "Market": "KOSDAQ"}])]
    src = FileListing(tmp_path, fetch=lambda m: rows + _kr(2000)[3:], now=Clock(NOW))
    src.refresh_if_stale("kr").join(5)
    data = json.loads((tmp_path / "fdr" / "kr.json").read_text())
    assert data["format"] == 2
    assert data["rows"][:3] == [["005930", "삼성전자", "KOSPI", 5969782550, "stock", None],
                                ["000001", "영", "KOSPI", None, "stock", None], ["000002", "없음", "KOSDAQ", None, "stock", None]]
    assert src.shares_of("kr", "005930") == 5969782550
    assert src.shares_of("kr", "000001") is None and src.shares_of("kr", "999999") is None
    assert src.shares_of("us", "AAPL") is None
    assert set(src.rows("kr")[0]) == {"market", "exchange", "code", "name"}  # Listed 4키 그대로


def test_listing_old_format_rows_used_and_refreshed(tmp_path):
    """옛 목록 파일(칸 3개, format 없음): 행은 그대로 쓰고 상장주식수는 None, 배경 갱신 시작 (D84)."""
    path = tmp_path / "fdr" / "kr.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"source": "fdr", "market": "kr", "fetched_at": "2026-12-08T04:00:00Z",
                                "rows": [["005930", "삼성전자", "KOSPI"]]}, ensure_ascii=False))
    gate = threading.Event()

    def fetch(market):
        gate.wait(5)
        return [{**r, "shares": 7} for r in _kr(2000)]

    src = FileListing(tmp_path, fetch=fetch, now=Clock(NOW))  # 같은 KST 날이지만 형식이 낡음
    assert [r["code"] for r in src.rows("kr")] == ["005930"]
    assert src.shares_of("kr", "005930") is None
    gate.set()
    for t in threading.enumerate():
        if t.name == "listing-kr":
            t.join(5)
    assert len(src.rows("kr")) == 2000 and src.shares_of("kr", "000001") == 7


def test_search_ignores_shares():
    """상장주식수를 어떻게 뒤섞어도 검색 결과가 완전히 같다 (D84). 검색 행 키는 4개 정확히."""
    base = [{"market": "kr", "exchange": "KOSPI", "code": f"0{i:05d}", "name": f"가나{'다' * (i % 3)}"}
            for i in range(40)]

    class Src:
        name = "t"

        def __init__(self, shares):
            self.shares = shares

        def rows(self, market):
            return base if market == "kr" else []

        def shares_of(self, market, code):
            return self.shares(code)

    results = [listing.search(Src(f), q) for f in (lambda c: int(c), lambda c: -int(c), lambda c: 0,
                                                    lambda c: None) for q in ("가나", "00")]
    assert all(r == results[0] or r == results[1] for r in results)
    for q_idx in range(2):
        variants = results[q_idx::2]
        assert all(v == variants[0] for v in variants)
    assert all(set(r) == {"market", "exchange", "code", "name"} for r in results[0])


def _calls(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
            yield name, owner, node


def test_shares_only_in_listing_and_stocks_and_never_sorted():
    """상장주식수는 listing·stocks·board·providers에만 (D84·D100·D115). backtest의 `shares`는 모의매매 보유 수량(다른 뜻)이라
    판단 코드는 빼고 본다: 판단 코드는 표시 모듈을 아예 import하지 못한다(아래 경계 테스트).
    sort·sorted·min·max·heapq 안의 `shares`는 board.cap_order 한 함수만(시가총액 탭)."""
    users = [p for p in PY_FILES if p not in DECISION_FILES and "shares" in p.read_text("utf-8")]
    assert {p.name for p in users if not _in_providers(p)} == {"board.py", "listing.py", "stocks.py"}
    for path in users:
        name = path.name
        tree = ast.parse(path.read_text("utf-8"))
        allowed = set()
        if path == APP_DIR / "board.py":
            cap = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "cap_order")
            allowed = {id(n) for n in ast.walk(cap)}
        for fn, owner, node in _calls(tree):
            if (fn in ("sort", "sorted", "min", "max") or owner == "heapq") and id(node) not in allowed:
                assert "shares" not in ast.unparse(node), (name, ast.unparse(node))


def test_real_mode_startup_refreshes_in_background(tmp_path, monkeypatch):
    """가짜 모드가 아닐 때 앱 시작이 깨지지 않고, 목록 갱신은 배경에서만 (네트워크 대신 가짜 fetch)."""
    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "t.db"))
    us = [{"market": "us", "exchange": "NASDAQ", "code": "A" + chr(65 + i % 26) * (1 + i // 26 % 3),
           "name": f"n{i}"} for i in range(5000)]
    src = FileListing(tmp_path / "listings", fetch=lambda m: _kr(2000) if m == "kr" else us, now=Clock(NOW))
    monkeypatch.setattr(listing, "_FILE_LISTINGS", {"fdr": src})
    with TestClient(app):
        for t in threading.enumerate():
            if t.name.startswith("listing-"):
                t.join(5)
    assert sorted(p.name for p in _files(tmp_path / "listings")) == ["kr.json", "us.json"]
    assert get_registry().get(DailyFeed, "kr")[0] == "fdr"  # 표시용 일봉은 아직 FDR (S11c에서 토스)


# ---- 경계 (D72·D76) -----------------------------------------------------------

def _imports(path):
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            names.add(mod)
            names.update(f"{mod}.{a.name}" if mod else a.name for a in node.names)
    return names


PY_FILES = sorted(APP_DIR.rglob("*.py"))
PROVIDERS_DIR = APP_DIR / "providers"
DECISION_FILES = [APP_DIR / f for f in ("backtest.py", "runs.py", "proposer.py", "proposals.py", "versions.py")]
DECISION_FILES += sorted((APP_DIR / "guardrails").glob("*.py"))
DISPLAY = {"listing", "stocks", "chart", "market", "board", "providers", "sectors"}  # 표시 모듈 (D90·D100·D115·D128), providers = 패키지 전체
DISPLAY_WORDS = ("QuoteSource", "FdrQuotes", "FakeQuotes", "quote_source", "Instrument", "Candle",
                 "TossClient", "toss_client", "board_source",
                 "Registry", "get_registry", "QuoteFeed", "DailyFeed", "Ohlcv", "ProviderHttp",  # D115 추가
                 "DepthFeed", "ActivityFeed", "SectorFeed")  # D128 추가


def _in_providers(path):
    return PROVIDERS_DIR in path.parents


def _uses_display(path):
    names = _imports(path)
    parts = {part for n in names for part in n.split(".")}
    text = path.read_text("utf-8")
    return bool(parts & DISPLAY) or any(w in text for w in DISPLAY_WORDS)


def test_fdr_only_in_prices_and_fdr_provider():
    """FinanceDataReader = 백테스트(prices.py) + providers/fdr/만 (D115)."""
    users = [p for p in PY_FILES if "FinanceDataReader" in p.read_text("utf-8")]
    assert APP_DIR / "prices.py" in users
    assert all(p == APP_DIR / "prices.py" or p.parent == PROVIDERS_DIR / "fdr" for p in users), users


def test_decision_code_does_not_see_display_quotes():
    for path in DECISION_FILES:
        names = _imports(path)
        assert not [n for n in names if re.search(r"\b(listing|stocks|chart|market|board|toss|providers|sectors)\b", n)], \
            path.name
        text = path.read_text("utf-8")
        assert not [w for w in DISPLAY_WORDS if w in text], path.name


def test_display_code_is_classified():
    """새 모듈 자동 포함 (D90·D115): 표시 글자·모듈을 쓰는 app 파일은 DISPLAY ∪ {prices, routes, main} 안이거나
    providers 패키지 안이어야 한다."""
    allowed = DISPLAY | {"prices", "routes", "main"}  # main = 앱 시작(lifespan)의 설정 확인·목록 배경 갱신
    users = {p.stem for p in PY_FILES if p.parent == APP_DIR and _uses_display(p)}
    assert users <= allowed, users - allowed
    assert not [p for p in PY_FILES if p.parent != APP_DIR and not _in_providers(p) and _uses_display(p)]


def test_ref_built_only_by_display_entry():
    """외부 호출 대상(Ref)은 목록·고정 표를 거친 표시 코드만 만든다 (D76·D90)."""
    users = {p for p in PY_FILES if re.search(r"\bRef\(", p.read_text("utf-8"))}
    # listing = 공급자 목록 자기 코드로 종목 정보를 채울 때만(S11f)
    assert {p.stem for p in users if not _in_providers(p)} <= {"stocks", "market", "board", "listing"}


def test_display_modules_do_not_write_db():
    pat = re.compile(r"\b(INSERT|UPDATE|DELETE)\b")
    files = [APP_DIR / f"{name}.py" for name in DISPLAY] + sorted(PROVIDERS_DIR.rglob("*.py"))
    for path in files:
        if path.exists():
            assert not pat.search(path.read_text("utf-8")), path.name


def _snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in _files(root)}


def test_backtest_cache_untouched_by_stock_screen(client, tmp_path):
    """표시용 시세는 data/prices(백테스트 캐시)에 닿지 않는다 (D27·D72)."""
    before = _snapshot(prices.DEFAULT_CACHE_DIR)
    for path in ("/api/stocks/kr/005930", "/api/stocks/us/AAPL?range=3y&interval=w", "/api/stocks/kr/000660",
                 "/api/board?sort=amount", "/api/board?sort=cap", "/api/board/preview?market=kr&code=005930"):
        assert client.get(path).status_code == 200
    q = FdrQuotes(tmp_path / "quotes", fetch=lambda *a: RAW, now=Clock(NOW))
    q.daily(SAMSUNG)
    assert _snapshot(prices.DEFAULT_CACHE_DIR) == before
