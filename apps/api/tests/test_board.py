"""종목 메인 표·토스 연결 (S10b, docs/steps/S10b.arch.md, D93~D101). 네트워크 없음(가짜 transport)."""
import json
import re
import stat
import threading
from pathlib import Path

import httpx
import pytest

from app import board, toss
from app.listing import FakeListing
from app.prices import FakeQuotes

APP_DIR = Path(__file__).resolve().parents[1] / "app"
PY_FILES = sorted(APP_DIR.rglob("*.py"))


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


def test_fake_us_is_unavailable_path(client):
    res = client.get("/api/board", params={"market": "us"}).json()
    assert res["state"] == "unavailable" and res["rows"] == [] and res["currency"] == "USD"


def test_bad_params_422(client):
    assert client.get("/api/board", params={"sort": "popular"}).status_code == 422
    assert client.get("/api/board", params={"market": "jp"}).status_code == 422


def test_not_connected_without_keys(monkeypatch, tmp_path):
    monkeypatch.delenv("AUTOTRADE_PRICES", raising=False)
    monkeypatch.delenv("TOSS_CLIENT_ID", raising=False)
    monkeypatch.delenv("TOSS_CLIENT_SECRET", raising=False)
    monkeypatch.setattr(toss, "ENV_PATH", tmp_path / ".env")
    monkeypatch.setattr(toss.credentials, "__defaults__", (tmp_path / ".env",))
    made = []
    monkeypatch.setattr(toss, "TossClient", lambda *a, **k: made.append(1))
    res = board.view(FakeListing(), "kr", "amount")
    assert res["state"] == "not_connected" and res["rows"] == [] and made == []


def test_credentials_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("TOSS_CLIENT_ID", raising=False)
    monkeypatch.delenv("TOSS_CLIENT_SECRET", raising=False)
    env = tmp_path / ".env"
    env.write_text("TOSS_CLIENT_ID=\nTOSS_CLIENT_SECRET=\n")
    assert toss.credentials(env) is None
    env.write_text("TOSS_CLIENT_ID=abc\nTOSS_CLIENT_SECRET=xyz\n")
    assert toss.credentials(env) == ("abc", "xyz")
    import os
    assert "TOSS_CLIENT_ID" not in os.environ  # os.environ에 안 넣음


def test_cache_ttl_and_stale(client, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(board, "_now", lambda: clock[0])
    calls = []
    real = board._fake

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(board, "_fake", counting)
    client.get("/api/board")
    client.get("/api/board")
    assert len(calls) == 1  # 30초 안은 캐시
    clock[0] += 31

    def boom(*a, **k):
        raise RuntimeError("down")

    monkeypatch.setattr(board, "_fake", boom)
    res = client.get("/api/board").json()
    assert res["state"] == "ok" and res["stale"] is True and len(res["rows"]) == 7
    board.clear_cache()
    assert client.get("/api/board").json()["state"] == "unavailable"


# ---- 미리보기 (D101) --------------------------------------------------------------

class SpyQuotes(FakeQuotes):
    def __init__(self):
        super().__init__()
        self.calls = []

    def daily(self, inst):
        self.calls.append(inst.code)
        return super().daily(inst)


def test_preview_only_for_codes_in_table(client):
    from app.main import app
    from app import prices

    spy = SpyQuotes()
    app.dependency_overrides[prices.quote_source] = lambda: spy
    try:
        assert client.get("/api/board/preview", params={"code": "005930"}).json() == {"preview": None}
        assert spy.calls == []  # 표를 아직 안 불렀으면 외부 호출 0
        client.get("/api/board", params={"sort": "amount"})
        for code in ("005935", "AAPL", "999999", "../x"):
            assert client.get("/api/board/preview", params={"code": code}).json() == {"preview": None}
        assert spy.calls == []
        p = client.get("/api/board/preview", params={"code": "005930"}).json()["preview"]
        assert spy.calls == ["005930"]
        assert p["code"] == "005930" and p["name"] == "삼성전자" and p["decimals"] == 0
        assert p["bars"][-1] == ["2026-12-04", 59000, 60000, 58500, 59500]
        assert p["bars"][0][0] >= "2026-09-04" and len(p["bars"][0]) == 5
    finally:
        app.dependency_overrides.clear()


# ---- 실제 쪽 조립(가짜 토스 클라이언트) ---------------------------------------------

class StubClient:
    client_id = "stub"

    def __init__(self, items, ranked_at="2026-12-08T10:23:00+09:00"):
        self.result = toss.RankingResult(ranked_at, items)
        self.data_dir = Path("/nonexistent")

    def rankings(self, market, kind, count=100):
        return self.result


def item(rank, symbol, last, base, volume=100, amount=1000, rate=None):
    return toss.RankItem(rank, symbol, last, base, rate, volume, amount)


def test_ranked_filters_and_renumbers():
    items = [
        item(1, "005935", 46400, 46800),  # 우선주
        item(2, "069500", 35000, 34800),  # 목록에 없음
        item(3, "439990", 2050, 2000),  # 스팩
        item(4, "263750", 40000, 40000, volume=0),  # 거래정지
        item(5, "005930", 59500, 59000, rate=0.0085),
        item(6, "000660", 99900, 100800, rate=-0.0089),
    ]
    res = board._ranked(StubClient(items), FakeListing(), "kr", "amount")
    assert [(r["rank"], r["code"]) for r in res["rows"]] == [(1, "005930"), (2, "000660")]
    assert res["rows"][0]["change_pct"] == 0.85 and res["rows"][1]["change_pct"] == -0.89
    assert res["rows"][0]["market_cap"] == 5_000_000_000 * 59500
    assert res["as_of"] == "2026-12-08T10:23:00+09:00"


def test_ranked_keeps_20_rows():
    items = [item(i + 1, "005930", 100, 100) for i in range(30)]
    assert len(board._ranked(StubClient(items), FakeListing(), "kr", "volume")["rows"]) == 20


def test_empty_rankings_ok_with_no_rows():
    res = board._ranked(StubClient([], ranked_at=None), FakeListing(), "kr", "gainers")
    assert res["state"] == "ok" and res["rows"] == [] and res["as_of"] is None


def test_cap_order_is_shares_times_price():
    assert [c for c, *_ in board.cap_order([("A", 10, 5), ("B", 2, 30), ("C", 50, 1), ("D", 5, 10)])] == ["B", "A", "C", "D"]


def test_us_symbol_mapping():
    assert board._code("us", "BRK.B") == "BRK-B" and board._symbol("us", "BRK-B") == "BRK.B"


# ---- 토스 연결 (D96·D97) ------------------------------------------------------------

class Server:
    """가짜 토스. 토큰 발급 수, 받은 경로를 센다."""

    def __init__(self):
        self.tokens = 0
        self.paths = []
        self.revoke_next = False
        self.lock = threading.Lock()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        with self.lock:
            self.paths.append((request.method, request.url.path))
            if request.url.path == "/oauth2/token":
                self.tokens += 1
                return httpx.Response(200, json={"access_token": f"t{self.tokens}", "expires_in": 86400})
            auth = request.headers.get("Authorization", "")
            if self.revoke_next:
                self.revoke_next = False
                return httpx.Response(401, json={"error": {"code": "token-revoked"}})
            assert auth.startswith("Bearer t")
            if request.url.path == "/api/v1/rankings":
                return httpx.Response(200, json={"result": {"rankedAt": "2026-12-08T10:23:00+09:00", "rankings": [
                    {"rank": 1, "symbol": "005930", "currency": "KRW",
                     "price": {"lastPrice": 59500, "basePrice": 59000, "changeRate": 0.0085},
                     "tradingVolume": 300, "tradingAmount": 1000}]}})
            if request.url.path == "/api/v1/prices":
                return httpx.Response(200, json={"result": [{"symbol": "005930", "lastPrice": 59500, "timestamp": "x"}]})
            return httpx.Response(429, headers={"Retry-After": "5"})


def make(tmp_path, server, clock=None):
    return toss.TossClient("id", "secret", data_dir=tmp_path, transport=httpx.MockTransport(server),
                           clock=clock or (lambda: 1_000_000.0), sleep=lambda s: None)


def test_allowed_paths_exact():
    assert toss.ALLOWED == {("POST", "/oauth2/token"), ("GET", "/api/v1/rankings"), ("GET", "/api/v1/prices"),
                            ("GET", "/api/v1/stocks"), ("GET", "/api/v1/candles")}
    assert [p for m, p in toss.ALLOWED if m == "POST"] == ["/oauth2/token"]


def test_forbidden_path_blocked_before_network(tmp_path):
    server = Server()
    c = make(tmp_path, server)
    with pytest.raises(toss.TossForbidden):
        c._get("/api/v1/stocks/005930/investor-trading", {})
    with pytest.raises(toss.TossForbidden):
        c.rankings("KR", "TOSS_SECURITIES_BUY")
    assert server.paths == []


def test_token_reuse_file_mode_and_refresh(tmp_path):
    server = Server()
    now = [1_000_000.0]
    c = make(tmp_path, server, clock=lambda: now[0])
    assert c.rankings("KR", "MARKET_TRADING_AMOUNT").items[0].symbol == "005930"
    c.prices(["005930"])
    assert server.tokens == 1
    tok = tmp_path / "token.json"
    assert stat.S_IMODE(tok.stat().st_mode) == 0o600
    assert "secret" not in tok.read_text()
    # 다른 객체(재시작)는 파일 토큰을 그대로 쓴다
    make(tmp_path, server, clock=lambda: now[0]).prices(["005930"])
    assert server.tokens == 1
    now[0] += 86400 - 599  # 만료 10분 전 안쪽 → 재발급
    c.prices(["005930"])
    assert server.tokens == 2


def test_token_revoked_reissues_once(tmp_path):
    server = Server()
    c = make(tmp_path, server)
    c.prices(["005930"])
    server.revoke_next = True
    assert "005930" in c.prices(["005930"])
    assert server.tokens == 2
    assert [p for _, p in server.paths].count("/api/v1/prices") == 3


def test_concurrent_issue_once(tmp_path):
    server = Server()
    clients = [make(tmp_path, server) for _ in range(4)]
    threads = [threading.Thread(target=c.prices, args=(["005930"],)) for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert server.tokens == 1


def test_429_blocks_group_without_retry(tmp_path):
    server = Server()
    c = make(tmp_path, server)
    with pytest.raises(toss.TossError):
        c.stocks(["005930"])
    with pytest.raises(toss.TossError):
        c.stocks(["005930"])  # 그 그룹은 Retry-After까지 막힘 (네트워크 안 감)
    assert [p for _, p in server.paths].count("/api/v1/stocks") == 1
    c.prices(["005930"])  # 다른 그룹은 그대로


def test_client_repr_hides_secrets(tmp_path):
    assert "secret" not in repr(make(tmp_path, Server()))


# ---- 글자 경계 (D97) -----------------------------------------------------------------

FORBIDDEN = ("orders", "conditional-orders", "X-Tossinvest-Account", "/accounts", "/holdings", "/transactions",
             "buying-power", "sellable-quantity", "commissions")


def test_no_account_or_order_paths_in_app():
    for path in PY_FILES:
        text = path.read_text("utf-8")
        assert not [w for w in FORBIDDEN if w in text], path.name


def test_toss_words_only_in_toss():
    for word in ("tossinvest.com", "TOSS_CLIENT", "httpx"):
        users = sorted(p.name for p in PY_FILES if word in p.read_text("utf-8"))
        assert users == ["toss.py"], (word, users)


def test_gitignore_and_env_example():
    root = APP_DIR.parents[2]
    assert "apps/api/data/toss/" in (root / ".gitignore").read_text()
    example = (APP_DIR.parent / ".env.example").read_text()
    assert re.findall(r"^(TOSS_CLIENT_\w+)=(.*)$", example, re.M) == [("TOSS_CLIENT_ID", ""), ("TOSS_CLIENT_SECRET", "")]


def test_fixture_board_note_matches():
    data = json.loads((APP_DIR.parent / "fixtures" / "fake_stocks.json").read_text("utf-8"))
    assert "us" not in data["board"] and len(data["board"]["kr"]) == 11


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
    key = (board.FAKE_CLIENT, "kr", "amount")
    board._CACHE[key].data["as_of"] = "2026-12-05T10:00:00+09:00"  # 장중 다음 날 값
    assert client.get("/api/stocks/kr/005930").json()["stock"]["amount"] is None
    board._CACHE[key].data["as_of"] = "2026-12-04T06:00:00Z"  # UTC로 와도 현지(KST) 날짜로 비교
    assert client.get("/api/stocks/kr/005930").json()["stock"]["amount"]["value"] == 297500000000


def test_stock_amount_makes_no_external_call(monkeypatch, client):
    made = []
    monkeypatch.setattr(toss, "TossClient", lambda *a, **k: made.append(1))
    client.get("/api/stocks/kr/005930")
    assert made == []
