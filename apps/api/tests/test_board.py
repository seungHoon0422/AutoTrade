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
    assert len(calls) == 1  # 30초 안은 캐시
    clock[0] += 31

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
        for code in ("005935", "AAPL", "999999", "../x"):
            assert client.get("/api/board/preview", params={"code": code}).json() == {"preview": None}
        assert calls.calls == []
        p = client.get("/api/board/preview", params={"code": "005930"}).json()["preview"]
        assert calls.calls == ["005930"]
        assert p["code"] == "005930" and p["name"] == "삼성전자" and p["decimals"] == 0
        assert p["bars"][-1] == ["2026-12-04", 59000, 60000, 58500, 59500]
        assert p["bars"][0][0] >= "2026-09-04" and len(p["bars"][0]) == 5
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
