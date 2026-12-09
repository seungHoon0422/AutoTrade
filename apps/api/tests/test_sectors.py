"""S12g 섹터 (D126): 저장·역색인·패널·토스 변환. 네트워크 없음.

가짜 섹터(픽스처): 가짜전자 › 가짜반도체 › 가짜메모리(000660·005930), 가짜통신 › 가짜휴대폰(005930·035420·035720).
005930은 소분류 111과 자식 없는 중분류 21 두 곳, 051910은 중분류 11(자식 111에 없음), 122630(ETF)은 없음.
"""
import json
from datetime import date, datetime, timezone
from decimal import Decimal

from app import listing, sectors
from app.providers.base import Sector, SectorMember, Unavailable
from app.providers.fake import FakeFeeds, FakeProvider
from app.providers.registry import Registry, get_registry
from app.providers.toss import client as tc

from test_providers import Server, feeds


def data(client, path, key):
    res = client.get(path)
    assert res.status_code == 200, res.text
    return res.json()[key]


def test_index_lowest_sectors_only():
    tree = [("1", "a", 0, None), ("11", "b", 1, "1"), ("111", "c", 2, "11"), ("2", "d", 0, None)]
    members = {"1": [("X", "x", None, "KRW"), ("Y", "y", None, "KRW")], "11": [("X", "x", None, "KRW"), ("Y", "y", None, "KRW")],
               "111": [("X", "x", None, "KRW")], "2": [("X", "x", None, "KRW")]}
    idx = sectors._index(tree, members)
    assert idx == {"X": ["111", "2"], "Y": ["11"]}  # 트리 순서. 대분류 1·중분류 11은 자식에 X가 있어 빠짐


def test_sectors_fake_paths_rows_and_me(client):
    p = data(client, "/api/stocks/kr/005930/sectors", "sectors")
    assert (p["state"], p["source"], p["stale"]) == ("ok", "fake", False)
    d = p["data"]
    assert d["saved_on"] == "2026-12-04" and d["decimals"] == 0
    paths = [[x["name"] for x in g["path"]] for g in d["groups"]]
    assert sorted(paths) == [["가짜전자", "가짜반도체", "가짜메모리"], ["가짜통신", "가짜휴대폰"]]
    mem = next(g for g in d["groups"] if g["path"][-1]["id"] == "111")
    assert [r["code"] for r in mem["rows"]] == ["005930", "000660"]  # 시가총액 순(응답 순서) 그대로
    # 시가총액은 현재가와 같이(prices=1)만: 머리와 같은 식 = 발행주식수 × 현재가 (D131)
    assert mem["rows"][0] == {"code": "005930", "name": "삼성전자", "market_cap": None, "cap_currency": None,
                              "me": True, "listed": True, "price": None}
    assert mem["total"] == 2
    # 가격은 prices=1일 때만
    assert all(r["price"] is None for g in d["groups"] for r in g["rows"])
    # 순번·순위·요약·등락률 칸 없음
    assert set(mem) == {"path", "total", "rows"} and set(d) == {"saved_on", "groups", "price_at", "price_currency", "decimals"}


def test_sectors_prices_listed_only_and_cached(client):
    """목록 확인 코드만 현재가 1회, 60초(장 밖은 더 길게) 메모리."""
    calls = []

    class Count(FakeFeeds):
        def quotes(self, refs):
            calls.append(sorted(r.code for r in refs))
            return super().quotes(refs)

    from app.main import app

    prov = FakeProvider()
    prov._feeds = Count()
    app.dependency_overrides[get_registry] = lambda: Registry({"fake": prov}, "fake", routes={}, now=prov.now)
    try:
        d = data(client, "/api/stocks/kr/005930/sectors?prices=1", "sectors")["data"]
        row = {r["code"]: r for g in d["groups"] for r in g["rows"]}
        assert row["005930"]["price"] == 59500 and row["000660"]["price"] == 99900
        assert d["price_at"] == "2026-12-04T15:30:00+09:00" and d["price_currency"] == "KRW"
        assert calls == [["000660", "005930", "035420", "035720"]]
        data(client, "/api/stocks/kr/005930/sectors?prices=1", "sectors")
        assert len(calls) == 1
    finally:
        app.dependency_overrides.clear()


def test_sector_cap_equals_head_formula_one_info_batch(client):
    """섹터 목록 시가총액 = 상세 머리와 같은 식(종목 정보 발행주식수 × 현재가), `/stocks`는 그날 일괄 1번 (D131)."""
    calls = []

    class Count(FakeFeeds):
        def info(self, refs):
            calls.append(sorted(r.code for r in refs))
            return super().info(refs)

    from app.main import app

    prov = FakeProvider()
    prov._feeds = Count()
    app.dependency_overrides[get_registry] = lambda: Registry({"fake": prov}, "fake", routes={}, now=prov.now)
    try:
        d = data(client, "/api/stocks/kr/005930/sectors?prices=1", "sectors")["data"]
        row = {r["code"]: r for g in d["groups"] for r in g["rows"]}
        shares = data(client, "/api/stocks/kr/000660/info", "info")["data"]["shares"]
        assert row["000660"]["market_cap"] == shares * row["000660"]["price"]
        assert row["005930"]["market_cap"] == 5_000_000_000 * 59500 and row["005930"]["cap_currency"] == "KRW"
        assert calls == [["000660", "005930", "035420", "035720"]]  # 한 번에
        data(client, "/api/stocks/kr/005930/sectors?prices=1", "sectors")
        data(client, "/api/stocks/kr/005930/info", "info")  # 상세와 같은 그날 캐시
        assert len(calls) == 1
    finally:
        app.dependency_overrides.clear()


def test_sectors_etf_and_us(client):
    assert data(client, "/api/stocks/kr/122630/sectors", "sectors")["data"]["groups"] == []  # ETF 칸 숨김
    us = data(client, "/api/stocks/us/AAPL/sectors?prices=1", "sectors")["data"]
    assert [[x["name"] for x in g["path"]] for g in us["groups"]] == [["가짜통신", "가짜휴대폰"]]
    rows = us["groups"][0]["rows"]
    # 미국 시가총액도 머리와 같은 식(발행주식수 × 현재가, 달러). 저장 값(원화 환산)은 안 씀 (D131)
    assert rows[0]["code"] == "AAPL" and rows[0]["price"] == 161.25
    assert rows[0]["market_cap"] == 15_000_000_000 * 161.25 and rows[0]["cap_currency"] == "USD"
    assert rows[1] == {"code": "MSFT", "name": "마이크로소프트", "market_cap": None, "cap_currency": None, "me": False,
                       "listed": True, "price": 335.0}  # 발행주식수 없음 → 빈칸(지어내지 않음)
    assert us["price_currency"] == "USD" and us["decimals"] == 2
    assert data(client, "/api/stocks/kr/999999/sectors", "sectors") is None


def test_sectors_not_connected_without_key():
    assert sectors.panel(listing.FakeListing(), get_registry(), "kr", "005930")["state"] == "not_connected"


def test_list_first_50_plus_me():
    tree = [("9", "s", 0, None)]
    rows = [(f"{i:06d}", f"n{i}", Decimal(1000 - i), "KRW") for i in range(80)]
    saved = sectors.Saved(date(2026, 12, 4), tree, {"9": rows})
    assert saved.index["000070"] == ["9"]

    class L:
        def rows(self, market):
            return [{"market": "kr", "exchange": "KOSPI", "code": c, "name": n} for c, n, _, _ in rows]

    st = sectors._State(saved=saved)
    sectors._STATES[("fake", "fake", "kr")] = st

    class R:
        writes_files = False

        def get(self, cap, scope):
            return "fake", None

        def owner(self, src):
            return "fake"

        def now(self):
            return datetime(2026, 12, 4, 11, tzinfo=timezone.utc)

    p = sectors.panel(L(), R(), "kr", "000070")
    g = p["data"]["groups"][0]
    assert len(g["rows"]) == 51 and g["rows"][-1]["code"] == "000070" and g["rows"][-1]["me"] and g["total"] == 80
    assert [r["code"] for r in g["rows"][:50]] == [c for c, _, _, _ in rows[:50]]


class FileReg:
    """파일을 쓰는 구성 흉내(가짜 공급자 + writes_files)."""

    def __init__(self, prov, now):
        self.prov, self._now, self.writes_files = prov, now, True

    def get(self, cap, scope):
        return "toss", self.prov.feeds()[cap][0]

    def of(self, name, cap, scope):
        return self.prov.feeds()[cap][0]

    def owner(self, src):
        return "o"

    def now(self):
        return self._now


def test_save_file_background_stale_and_failure(tmp_path, monkeypatch):
    """파일 저장(형식 1, 응답 순서), 날짜 바뀌면 전날 저장본 stale + 배경 다시 저장, 실패하면 파일 그대로 + 10분 안 다시 안 함."""
    monkeypatch.setattr(sectors, "DATA_DIR", tmp_path)
    jobs = []
    monkeypatch.setattr(sectors, "_spawn", jobs.append)
    src = listing.FakeListing()
    prov = FakeProvider()
    day1 = datetime(2026, 12, 4, 2, tzinfo=timezone.utc)
    reg = FileReg(prov, day1)
    assert sectors.panel(src, reg, "kr", "005930")["state"] == "unavailable"  # 저장본 없음 → 배경 저장 시작
    assert len(jobs) == 1 and sectors.panel(src, reg, "kr", "005930")["state"] == "unavailable" and len(jobs) == 1
    jobs.pop()()
    saved = json.loads((tmp_path / "toss" / "sectors_kr.json").read_text("utf-8"))
    assert saved["format"] == 1 and saved["date"] == "2026-12-04"
    assert saved["sectors"][0] == ["1", "가짜전자", 0, None]
    assert saved["members"]["21"][0] == ["005930", "삼성전자", "297500000000000", "KRW"]  # 거래량·거래대금 없음
    ok = sectors.panel(src, reg, "kr", "005930")
    assert ok["state"] == "ok" and ok["stale"] is False and not jobs

    # 다음 날: 전날 저장본 stale + 다시 저장, 실패하면 파일 유지·10분 안 다시 안 함
    reg._now = datetime(2026, 12, 7, 2, tzinfo=timezone.utc)

    class Broken(FakeFeeds):
        def members(self, sector_id, market):
            raise Unavailable("x")

    prov._feeds = Broken()
    sectors.clear()  # 재시작: 파일에서 읽음
    p = sectors.panel(src, reg, "kr", "005930")
    assert p["state"] == "ok" and p["stale"] is True and p["data"]["saved_on"] == "2026-12-04"
    jobs.pop()()
    assert json.loads((tmp_path / "toss" / "sectors_kr.json").read_text("utf-8"))["date"] == "2026-12-04"
    sectors.panel(src, reg, "kr", "005930")
    assert not jobs  # 실패 뒤 10분 안 다시 안 함


SECTORS = {"result": {"sectors": [
    {"sectorId": "169", "name": "반도체", "depth": 0, "parentSectorId": None},
    {"sectorId": "553", "name": "종합반도체", "depth": 1, "parentSectorId": "169"}]}}
MEMBERS_US = {"result": {"stocks": [
    {"symbol": "BRK.B", "name": "버크셔", "volume": "1", "tradingAmount": "2", "marketCapitalization": "1196999710011105",
     "currency": "KRW"},
    {"symbol": "MU", "name": "마이크론", "volume": None, "tradingAmount": None, "marketCapitalization": None, "currency": "KRW"}]}}


def test_toss_sectors_and_members_convert(tmp_path):
    server = Server({tc.SECTORS: SECTORS, "/api/v1/sectors/553/stocks": MEMBERS_US})
    f = feeds(tmp_path, server)
    assert f.sectors() == [Sector("169", "반도체", 0, None), Sector("553", "종합반도체", 1, "169")]
    m = f.members("553", "us")
    assert m == [SectorMember("BRK-B", "버크셔", Decimal("1196999710011105"), "KRW"), SectorMember("MU", "마이크론", None, "KRW")]
    req = [r for r in server.requests if r.url.path.endswith("/stocks")][0]
    assert req.url.params["marketCountry"] == "US"
    assert f.http._routes[("GET", tc.SECTOR_STOCKS)].group == "SECTOR" and "SECTOR" in tc.SERIAL
    assert tc.RATES["SECTOR"] == 4.0  # 실호출 한도 5 × 0.8
