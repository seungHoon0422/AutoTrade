"""시장: 지수 5개와 원/달러 (S9b, docs/steps/S9b.arch.md, D86~D88·D91). 네트워크 없음."""
import json
import threading
from datetime import date, datetime, timezone

import pytest

from app import market
from app.main import app
from app.providers.base import ProviderError, Ref
from app.providers.cache import DailyFileCache
from app.providers.fake import FIXTURE_PATH, FakeFeeds, FakeProvider, dates
from app.providers.fdr import FdrProvider
from app.providers.fdr.candles import INDEX_SYMBOL, FdrDaily
from app.providers.registry import Registry, get_registry

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}


def _ref(code):
    """가짜 공식을 테스트 쪽에서 따로 계산 (S9a arch 9절, S9b arch 4절)."""
    data = json.loads(FIXTURE_PATH.read_text("utf-8"))
    ix = next(s for s in data["indices"] if s["code"] == code)
    q = ix["quote"]
    out, prev = [], None
    for i, day in enumerate(dates(ix.get("end", data["end"]))):
        c = q["base"] + q["step"] * abs((i + q["phase"]) % 40 - 20)
        o = c if prev is None else prev
        v = q.get("volume")
        out.append((day, o, max(o, c) + q["step"], min(o, c) - q["step"], c,
                    None if v is None else v * (1 + (i + q["phase"]) % 5)))
        prev = c
    return out


# ---- GET /api/market ---------------------------------------------------------

def test_market_items_order_values_and_failure(client):
    res = client.get("/api/market")
    assert res.status_code == 200
    items = res.json()["items"]
    assert [i["code"] for i in items] == ["KS11", "KQ11", "US500", "IXIC", "DJI", "USDKRW"]
    assert [i["name"] for i in items] == ["코스피", "코스닥", "S&P 500", "나스닥", "다우", "원/달러 환율"]
    by = {i["code"]: i for i in items}
    assert by["DJI"] == {"code": "DJI", "name": "다우", "kind": "index", "unit": "point", "decimals": 2,
                         "error": "prices_unavailable",
                         "live": {"state": "unsupported", "source": None, "as_of": None, "stale": False, "data": None}}
    assert [i["code"] for i in items if "error" in i] == ["DJI"]
    # 마지막 값·전날 대비·날짜 (국내와 미국 칸 날짜가 다름)
    expect = {
        "KS11": ("2026-12-04", 2625.0, -12.5, -0.47),
        "KQ11": ("2026-12-04", 742.0, -3.5, -0.47),
        "US500": ("2026-12-03", 5100.0, 25.0, 0.49),
        "IXIC": ("2026-12-03", 16080.0, 80.0, 0.5),
        "USDKRW": ("2026-12-04", 1337.5, -2.5, -0.19),
    }
    for code, (day, close, change, pct) in expect.items():
        it = by[code]
        assert (it["last"]["date"], it["last"]["close"], it["change"], it["change_pct"]) == (day, close, change, pct)
        ref = _ref(code)
        assert it["last"]["close"] == ref[-1][4] and it["prev"]["close"] == ref[-2][4]
        # 작은 추이 = 마지막 봉 − 1개월 이상 종가
        start = "2026-11-04" if day == "2026-12-04" else "2026-11-03"
        assert it["spark"] == [[b[0], b[4]] for b in ref if b[0] >= start]
    assert by["USDKRW"]["kind"] == "fx" and by["USDKRW"]["unit"] == "KRW"
    assert by["KS11"]["unit"] == "point"
    text = res.text
    assert "shares" not in text and "market_cap" not in text  # 순위·규모 정보 없음 (D46·D89)


def test_market_slow_item_is_error_not_blocking(client, monkeypatch):
    release = threading.Event()

    class Slow(FakeFeeds):
        def daily(self, ref, since):
            if ref.code == "KQ11":
                release.wait(2)
            return super().daily(ref, since)

    prov = FakeProvider()
    prov._feeds = Slow()
    try:
        items = market.items(Registry({"fake": prov}, "fake", routes={}, now=prov.now), wait_s=0.2)
    finally:
        release.set()
    by = {i["code"]: i for i in items}
    assert by["KQ11"]["error"] == "prices_unavailable"
    assert "last" in by["KS11"] and "error" in by["DJI"]


# ---- GET /api/market/{code} --------------------------------------------------

def test_index_view_shape(client):
    res = client.get("/api/market/KS11")
    assert res.status_code == 200
    ix = res.json()["index"]
    assert {k: ix[k] for k in ("code", "name", "kind", "unit", "decimals", "currency")} == {
        "code": "KS11", "name": "코스피", "kind": "index", "unit": "point", "decimals": 2, "currency": None}
    ref = _ref("KS11")
    assert ix["last"] == {"date": ref[-1][0], "open": ref[-1][1], "high": ref[-1][2], "low": ref[-1][3],
                          "close": ref[-1][4], "volume": ref[-1][5]}
    assert [tuple(b) for b in ix["chart"]["bars"]] == ref
    assert len(ix["days"]) == 20 and ix["experience"] == "beginner"
    for key in ("market", "exchange", "shares", "market_cap", "relation"):
        assert key not in ix


def test_index_fx_has_no_volume_and_krw(client):
    ix = client.get("/api/market/USDKRW", params={"range": "3y", "interval": "w"}).json()["index"]
    assert ix["currency"] == "KRW" and ix["kind"] == "fx"
    assert all(b[5] is None for b in ix["chart"]["bars"])
    assert ix["last"]["volume"] is None and all(d["volume"] is None for d in ix["days"])
    assert (ix["chart"]["range"], ix["chart"]["interval"]) == ("3y", "w")


def test_index_experience(client):
    client.post("/api/onboarding", json=US_EXPERT)
    assert client.get("/api/market/IXIC").json()["index"]["experience"] == "expert"


def test_index_prices_unavailable(client):
    res = client.get("/api/market/DJI")
    assert res.status_code == 503
    assert res.json() == {"detail": "prices_unavailable",
                          "index": {"code": "DJI", "name": "다우", "kind": "index", "unit": "point"}}


@pytest.mark.parametrize("rng, interval, ok", [("1m", "w", False), ("6m", "m", False), ("1y", "m", True)])
def test_index_range_interval(client, rng, interval, ok):
    res = client.get("/api/market/KS11", params={"range": rng, "interval": interval})
    assert res.status_code == (200 if ok else 422)


@pytest.mark.parametrize("path", ["/api/market/ZZZ", "/api/market/ks11", "/api/market/USD-KRW",
                                  "/api/market/005930", "/api/market/..%2Fprices"])
def test_unknown_index_never_reaches_quotes(client, path, tmp_path):
    """표 밖 코드 → null, 외부 호출 0, 캐시 파일 0 (D76·D86)."""
    calls = []

    def fetch(*a):
        calls.append(a)
        return []

    reg = Registry({"fdr": FdrProvider(daily=FdrDaily(fetch=fetch))}, "fdr",
                   daily_cache=DailyFileCache(tmp_path / "quotes"))
    app.dependency_overrides[get_registry] = lambda: reg
    try:
        res = client.get(path)
        assert res.status_code in (200, 404)
        if res.status_code == 200:
            assert res.json() == {"index": None}
    finally:
        app.dependency_overrides.pop(get_registry, None)
    assert calls == []
    assert not (tmp_path / "quotes").exists()


def test_fixed_table_symbols():
    """표 = 우리 코드(Ref) + 이름. FDR 심볼은 FDR 공급자 안 고정 표에서만(환율 `/`는 주소·파일 이름에 안 들어감)."""
    assert [(e.code, e.ref.scope) for e in market.TABLE] == [
        ("KS11", "kr_index"), ("KQ11", "kr_index"), ("US500", "us_index"), ("IXIC", "us_index"),
        ("DJI", "us_index"), ("USDKRW", "fx")]
    assert all(e.ref.code == e.code and e.decimals == 2 for e in market.TABLE)
    assert [INDEX_SYMBOL[(e.ref.scope, e.code)] for e in market.TABLE] == ["KS11", "KQ11", "US500", "IXIC", "DJI",
                                                                         "USD/KRW"]


# ---- fx 마감 규칙 (D86) --------------------------------------------------------

def test_fx_drops_utc_today_and_freshness(tmp_path):
    usd = market.BY_CODE["USDKRW"].ref
    calls = []

    def fetch(symbol, start, end):
        calls.append((symbol, end))
        return [("2026-12-07", 1460.0, 1470.0, 1455.0, 1463.5, 0.0), ("2026-12-08", 1463.5, 1466.0, 1460.0, 1465.0, 0.0)]

    class Clock:
        now = datetime(2026, 12, 8, 0, 30, tzinfo=timezone.utc)  # 09:30 KST

        def __call__(self):
            return self.now

    clock = Clock()
    cache, feed = DailyFileCache(tmp_path, now=clock), FdrDaily(fetch=fetch, now=clock)
    bars = market.chart.candles(cache.daily("fdr", feed, usd), 2)
    assert bars == [("2026-12-07", 1460.0, 1470.0, 1455.0, 1463.5, None)]  # UTC 오늘 봉 버림, 거래량 0 → None
    assert calls == [("USD/KRW", "2026-12-08")]
    assert (tmp_path / "fdr" / "fx" / "USDKRW.json").exists()
    clock.now = datetime(2026, 12, 8, 23, 59, tzinfo=timezone.utc)  # 같은 UTC 날 → 신선
    cache.daily("fdr", feed, usd)
    assert len(calls) == 1
    clock.now = datetime(2026, 12, 9, 0, 1, tzinfo=timezone.utc)  # 다음 00:00 UTC 지남 → 다시
    cache.daily("fdr", feed, usd)
    assert len(calls) == 2


def test_fake_dji_fails():
    with pytest.raises(ProviderError):
        FakeFeeds().daily(market.BY_CODE["DJI"].ref, date.min)


def test_search_has_no_index(client):
    for q in ("코스피", "KS11", "다우", "환율"):
        names = [r["name"] for r in client.get("/api/stocks/search", params={"q": q}).json()["results"]]
        assert not [n for n in names if n in {e.name for e in market.TABLE}]
