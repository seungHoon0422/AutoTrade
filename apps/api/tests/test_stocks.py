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

from app import listing, prices, stocks
from app.listing import FdrListing, ListingUnavailable
from app.main import app
from app.prices import FakeQuotes, FdrQuotes, PriceError

APP_DIR = Path(__file__).resolve().parents[1] / "app"
US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}
KR_BEGINNER = {"experience": "beginner", "risk": "conservative", "market": "kr"}


# ---- 검색 (D69) ---------------------------------------------------------------

@pytest.mark.parametrize("q, names", [
    ("삼성", ["삼성전자", "삼성전자우"]),
    ("005930", ["삼성전자"]),
    ("00", ["삼성전자", "삼성전자우", "SK하이닉스"]),  # 코드 앞부분, 같은 칸은 이름 길이
    ("AAPL", ["Apple Inc."]),
    ("aapl", ["Apple Inc."]),
    ("apple", ["Apple Inc.", "Apple Hospitality REIT Inc"]),
    ("brk-b", ["Berkshire Hathaway Inc."]),
    ("BRKB", ["Berkshire Hathaway Inc."]),
    ("ＡＡＰＬ", ["Apple Inc."]),  # NFKC
    ("애플", []),  # 미국 한글 이름 안 함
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
    src = FdrListing(tmp_path / "listings", fetch=lambda m: (_ for _ in ()).throw(OSError("offline")))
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


# ---- 종목 머리 (D70·D73) -------------------------------------------------------

def test_head_005930_up(client):
    stock = client.get("/api/stocks/kr/005930").json()["stock"]
    assert {k: stock[k] for k in ("market", "exchange", "code", "name", "currency")} == {
        "market": "kr", "exchange": "KOSPI", "code": "005930", "name": "삼성전자", "currency": "KRW"}
    assert stock["last"] == {"date": "2026-12-04", "close": 59500}
    assert stock["prev"] == {"date": "2026-12-03", "close": 59000}
    assert (stock["change"], stock["change_pct"]) == (500, 0.85)


def test_head_aapl_down(client):
    """fake_stocks.json phase: 005930 마지막 날 상승, AAPL 마지막 날 하락 (arch 6절)."""
    stock = client.get("/api/stocks/us/AAPL").json()["stock"]
    assert stock["currency"] == "USD"
    assert stock["last"] == {"date": "2026-12-04", "close": 161.25}
    assert stock["prev"] == {"date": "2026-12-03", "close": 162.5}
    assert (stock["change"], stock["change_pct"]) == (-1.25, -0.77)


def test_prices_unavailable_carries_basics(client):
    res = client.get("/api/stocks/us/APLE")
    assert res.status_code == 503
    assert res.json() == {"detail": "prices_unavailable",
                          "stock": {"market": "us", "exchange": "NYSE", "code": "APLE",
                                    "name": "Apple Hospitality REIT Inc"}}


@pytest.mark.parametrize("path", ["/api/stocks/kr/999999", "/api/stocks/kr/abc", "/api/stocks/us/aapl",
                                  "/api/stocks/us/BRK.B", "/api/stocks/kr/0059300"])
def test_unknown_or_bad_format_is_null(client, path):
    res = client.get(path)
    assert res.status_code == 200
    assert res.json() == {"stock": None}


def test_market_and_range_validation(client):
    assert client.get("/api/stocks/jp/AAPL").status_code == 422
    assert client.get("/api/stocks/kr/005930", params={"range": "2y"}).status_code == 422
    assert client.get("/api/stocks/kr/005930").json()["stock"]["chart"]["range"] == "1y"


def test_not_listed_code_never_reaches_quotes(client):
    """목록에 있는 코드만 시세 호출 (D76): 목록 밖 코드로는 외부 호출도 캐시 파일도 없다."""
    calls = []

    class Spy:
        name = "spy"

        def daily(self, market, code):
            calls.append(code)
            return FakeQuotes().daily(market, code)

    app.dependency_overrides[prices.quote_source] = lambda: Spy()
    try:
        client.get("/api/stocks/kr/999999")
        client.get("/api/stocks/us/ZZZZ")
        client.get("/api/stocks/kr/abc")
        assert calls == []
        client.get("/api/stocks/kr/005930")
        assert calls == ["005930"]
    finally:
        app.dependency_overrides.pop(prices.quote_source, None)


# ---- 차트 (S7b, D73) ----------------------------------------------------------

@pytest.mark.parametrize("market, code, rng, n, first, high, low, change, pct", [
    ("kr", "005930", "1m", 23, ("2026-11-04", 51500), ("2026-12-04", 59500), ("2026-11-09", 50000), 8000, 15.53),
    ("kr", "005930", "3m", 66, ("2026-09-04", 53000), ("2026-10-12", 60000), ("2026-09-14", 50000), 6500, 12.26),
    ("kr", "005930", "1y", 262, ("2025-12-04", 51000), ("2026-01-05", 60000), ("2025-12-08", 50000), 8500, 16.67),
    ("kr", "005930", "5y", 1305, ("2021-12-06", 52500), ("2022-01-10", 60000), ("2021-12-13", 50000), 7000, 13.33),
    ("kr", "035720", "1y", 262, ("2025-12-04", 33900), ("2025-12-15", 36000), ("2026-01-12", 30000), -2100, -6.19),
    ("us", "BRK-B", "1m", 23, ("2026-11-04", 377.0), ("2026-11-19", 410.0), ("2026-11-04", 377.0), 0.0, 0.0),
])
def test_chart_values(client, market, code, rng, n, first, high, low, change, pct):
    stock = client.get(f"/api/stocks/{market}/{code}", params={"range": rng}).json()["stock"]
    ch = stock["chart"]
    assert ch["range"] == rng
    assert len(ch["points"]) == n
    assert ch["points"][0] == list(first)
    assert ch["first"] == {"date": first[0], "close": first[1]}
    assert ch["last"] == {"date": "2026-12-04", "close": stock["last"]["close"]}
    assert ch["high"] == {"date": high[0], "close": high[1]}
    assert ch["low"] == {"date": low[0], "close": low[1]}  # 같은 값이면 이른 날짜
    assert (ch["change"], ch["change_pct"]) == (change, pct)


def test_range_change_keeps_head(client):
    heads = []
    for rng in ("1m", "3m", "1y", "5y"):
        s = client.get("/api/stocks/kr/005930", params={"range": rng}).json()["stock"]
        heads.append((s["last"], s["prev"], s["change"], s["change_pct"]))
    assert len(set(json.dumps(h) for h in heads)) == 1


@pytest.mark.parametrize("last, months, start", [
    ("2026-12-04", 1, "2026-11-04"),
    ("2026-03-31", 1, "2026-02-28"),  # 말일 보정
    ("2024-02-29", 12, "2023-02-28"),
    ("2026-01-15", 3, "2025-10-15"),
    ("2026-12-04", 60, "2021-12-04"),
])
def test_range_start(last, months, start):
    assert stocks.range_start(last, months) == start


def test_single_bar_head_and_chart():
    listed = {"market": "kr", "exchange": "KOSPI", "code": "000001", "name": "가"}
    bars = [("2026-12-04", 1000)]
    h = stocks.head(listed, bars)
    assert h["prev"] is None and h["change"] is None and h["change_pct"] is None
    ch = stocks.chart("kr", bars, "1y")
    assert ch["points"] == [["2026-12-04", 1000]]
    assert ch["high"] == ch["low"] == ch["first"] == ch["last"]
    assert (ch["change"], ch["change_pct"]) == (0, 0.0)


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


# ---- 표시용 시세 캐시 (D71·D76) -----------------------------------------------

# 2026-12-08 05:00 UTC = 14:00 KST(장 마감 전) = 00:00 ET
NOW = datetime(2026, 12, 8, 5, 0, tzinfo=timezone.utc)
RAW = [("2026-12-04", 59499.6), ("2026-12-07", 60000.4), ("2026-12-08", 61000.0)]


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def _files(root):
    return sorted(p for p in root.rglob("*") if p.is_file()) if root.exists() else []


def test_quotes_cache_round_and_drop_intraday(tmp_path):
    calls = []

    def fetch(code, start, end):
        calls.append((code, start, end))
        return RAW

    q = FdrQuotes(tmp_path / "quotes", fetch=fetch, now=Clock(NOW))
    bars = q.daily("kr", "005930")
    assert bars == [("2026-12-04", 59500), ("2026-12-07", 60000)]  # 정수 반올림, 장중 오늘 봉 버림
    assert calls == [("005930", "2021-11-24", "2026-12-08")]  # 오늘 − 5년 − 14일 ~ 오늘
    assert _files(tmp_path / "quotes") == [tmp_path / "quotes" / "fdr" / "kr" / "005930.json"]
    assert q.daily("kr", "005930") == [("2026-12-04", 59500), ("2026-12-07", 60000)]
    assert len(calls) == 1  # 신선하면 다시 안 부름


def test_quotes_stale_refetch_overwrites(tmp_path):
    clock = Clock(NOW)
    n = {"v": 0}

    def fetch(code, start, end):
        n["v"] += 1
        return [("2026-12-04", 100 + n["v"])]

    q = FdrQuotes(tmp_path, fetch=fetch, now=clock)
    assert q.daily("kr", "005930") == [("2026-12-04", 101)]
    clock.now = datetime(2026, 12, 8, 7, 30, tzinfo=timezone.utc)  # 16:30 KST: 마감 기준 지남
    assert q.daily("kr", "005930") == [("2026-12-04", 102)]
    assert json.loads((tmp_path / "fdr" / "kr" / "005930.json").read_text())["bars"] == [["2026-12-04", 102]]


def test_quotes_us_round_half_up(tmp_path):
    q = FdrQuotes(tmp_path, fetch=lambda c, s, e: [("2026-12-04", 1.005), ("2026-12-07", 2.344)],
                  now=Clock(NOW))
    assert q.daily("us", "AAPL") == [("2026-12-04", 1.01), ("2026-12-07", 2.34)]


def test_quotes_failure_returns_stale_then_waits(tmp_path):
    clock = Clock(NOW)
    calls = []
    ok = {"v": True}

    def fetch(code, start, end):
        calls.append(code)
        if not ok["v"]:
            raise OSError("offline")
        return [("2026-12-04", 100)]

    q = FdrQuotes(tmp_path, fetch=fetch, now=clock)
    q.daily("kr", "005930")
    ok["v"] = False
    clock.now = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)  # 다음 날 마감 뒤 → 낡음
    assert q.daily("kr", "005930") == [("2026-12-04", 100)]  # 실패 → 낡은 파일 그대로
    assert q.daily("kr", "005930") == [("2026-12-04", 100)]
    assert len(calls) == 2  # 실패 후 60초는 다시 안 부름


def test_quotes_failure_without_file_is_price_error(tmp_path):
    calls = []

    def fetch(code, start, end):
        calls.append(code)
        raise OSError("offline")

    q = FdrQuotes(tmp_path, fetch=fetch, now=Clock(NOW))
    with pytest.raises(PriceError):
        q.daily("us", "AAPL")
    with pytest.raises(PriceError):
        q.daily("us", "AAPL")
    assert calls == ["AAPL"]
    assert _files(tmp_path) == []


def test_quotes_timeout_is_price_error(tmp_path):
    release = threading.Event()

    def slow(code, start, end):
        release.wait(2)
        return [("2026-12-04", 1.0)]

    q = FdrQuotes(tmp_path, fetch=slow, now=Clock(NOW), timeout_s=0.05)
    t0 = time.monotonic()
    with pytest.raises(PriceError):
        q.daily("us", "AAPL")
    assert time.monotonic() - t0 < 1
    release.set()


def test_quotes_same_code_fetched_once_under_concurrency(tmp_path):
    calls = []

    def fetch(code, start, end):
        calls.append(code)
        time.sleep(0.05)
        return [("2026-12-04", 100)]

    q = FdrQuotes(tmp_path, fetch=fetch, now=Clock(NOW))
    threads = [threading.Thread(target=q.daily, args=("kr", "005930")) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == ["005930"]


def test_fake_quotes_shape():
    bars = FakeQuotes().daily("kr", "005930")
    assert len(bars) == 1320
    assert bars[-1] == ("2026-12-04", 59500)
    assert all(datetime.fromisoformat(d).weekday() < 5 for d, _ in bars)
    with pytest.raises(PriceError):
        FakeQuotes().daily("us", "APLE")


# ---- 목록 캐시 (D67·D68) ------------------------------------------------------

def _kr(n):
    return [{"market": "kr", "exchange": "KOSPI", "code": f"{i:06d}", "name": f"종목{i}"} for i in range(n)]


def test_listing_missing_then_background_write(tmp_path):
    calls = []

    def fetch(market):
        calls.append(market)
        return _kr(2000)

    src = FdrListing(tmp_path, fetch=fetch, now=Clock(NOW))
    with pytest.raises(ListingUnavailable):
        src.rows("kr")  # 기다리지 않는다
    for t in threading.enumerate():
        if t.name == "listing-kr":
            t.join(5)
    assert len(src.rows("kr")) == 2000
    assert calls == ["kr"]
    assert src.refresh_if_stale("kr") is None  # 오늘 받은 것 = 신선


def test_listing_below_floor_not_written(tmp_path):
    src = FdrListing(tmp_path, fetch=lambda m: _kr(10), now=Clock(NOW))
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

    src = FdrListing(tmp_path, fetch=fetch, now=clock)
    src.refresh_if_stale("kr").join(5)
    clock.now = datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc)  # 다음 KST 날 → 낡음
    assert len(src.rows("kr")) == 2001  # 낡은 것을 바로 돌려준다
    gate.set()
    for t in threading.enumerate():
        if t.name == "listing-kr":
            t.join(5)
    assert len(src.rows("kr")) == 2002


def test_listing_normalize_rows():
    kr = listing.kr_rows([
        {"Code": "005930", "Name": "삼성전자", "Market": "KOSPI"},
        {"Code": "0126Z0", "Name": "영숫자", "Market": "KOSDAQ GLOBAL"},
        {"Code": "123456", "Name": "코넥스", "Market": "KONEX"},
        {"Code": "12345", "Name": "짧음", "Market": "KOSPI"},
    ])
    assert [(r["code"], r["exchange"]) for r in kr] == [("005930", "KOSPI"), ("0126Z0", "KOSDAQ")]
    us = listing.us_rows([
        ("NASDAQ", [{"Symbol": "AAPL", "Name": "Apple Inc."}, {"Symbol": "AAPL", "Name": "dup"}]),
        ("NYSE", [{"Symbol": "BRK B", "Name": "Berkshire"}, {"Symbol": "BF.B", "Name": "Brown"},
                  {"Symbol": "TFIN PR", "Name": "Pref"}, {"Symbol": "AAPL", "Name": "dup2"}]),
    ])
    assert [(r["code"], r["exchange"], r["name"]) for r in us] == [
        ("AAPL", "NASDAQ", "Apple Inc."), ("BRK-B", "NYSE", "Berkshire"), ("BF-B", "NYSE", "Brown")]


def test_real_mode_startup_refreshes_in_background(tmp_path, monkeypatch):
    """가짜 모드가 아닐 때 앱 시작이 깨지지 않고, 목록 갱신은 배경에서만 (네트워크 대신 가짜 fetch)."""
    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "t.db"))
    us = [{"market": "us", "exchange": "NASDAQ", "code": "A" + chr(65 + i % 26) * (1 + i // 26 % 3),
           "name": f"n{i}"} for i in range(5000)]
    src = FdrListing(tmp_path / "listings", fetch=lambda m: _kr(2000) if m == "kr" else us, now=Clock(NOW))
    monkeypatch.setattr(listing, "_FDR_LISTING", src)
    with TestClient(app):
        for t in threading.enumerate():
            if t.name.startswith("listing-"):
                t.join(5)
    assert sorted(p.name for p in _files(tmp_path / "listings")) == ["kr.json", "us.json"]
    assert isinstance(prices.quote_source(), FdrQuotes)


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
DECISION_FILES = [APP_DIR / f for f in ("backtest.py", "runs.py", "proposer.py", "proposals.py", "versions.py")]
DECISION_FILES += sorted((APP_DIR / "guardrails").glob("*.py"))


def test_fdr_only_in_prices_and_listing():
    users = sorted(p.name for p in PY_FILES if "FinanceDataReader" in p.read_text("utf-8"))
    assert users == ["listing.py", "prices.py"]


def test_decision_code_does_not_see_display_quotes():
    for path in DECISION_FILES:
        names = _imports(path)
        assert not [n for n in names if re.search(r"\b(listing|stocks)\b", n)], path.name
        text = path.read_text("utf-8")
        assert not [w for w in ("QuoteSource", "FdrQuotes", "quote_source") if w in text], path.name


def test_stocks_and_listing_do_not_write_db():
    pat = re.compile(r"\b(INSERT|UPDATE|DELETE)\b")
    for name in ("stocks.py", "listing.py"):
        assert not pat.search((APP_DIR / name).read_text("utf-8")), name
