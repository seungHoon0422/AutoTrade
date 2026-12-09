"""API 라우트 검증 — docs/steps/S2.arch.md 5절 케이스 1~8."""
import sqlite3

import pytest

from app import db, harness_builder

# 대표 3조합: (experience, risk, market) → S1 표 "종목 수/1회 비중/손절"
CASES = [
    ("beginner", "conservative", "kr", (5, 5, 3)),
    ("intermediate", "balanced", "us", (4, 15, 7)),
    ("expert", "aggressive", "kr", (3, 30, 8)),
]
PROFILE = {"experience": "beginner", "risk": "conservative", "market": "kr"}


def _kv(expected):
    n, size, stop = expected
    return {"max_positions": n, "position_size_pct": size, "stop_loss_pct": stop}


def test_agent_null_before_onboarding(client):
    res = client.get("/api/agent")
    assert res.status_code == 200
    assert res.json() == {"agent": None}


@pytest.mark.parametrize("experience,risk,market,expected", CASES)
def test_onboarding_creates_v1(client, experience, risk, market, expected):
    profile = {"experience": experience, "risk": risk, "market": market}
    res = client.post("/api/onboarding", json=profile)
    assert res.status_code == 201
    agent = res.json()["agent"]
    assert agent["version"] == 1
    assert agent["profile"] == profile
    assert agent["key_values"] == _kv(expected)
    for key, b in agent["basis"].items():
        assert b["base"] + b["adj"] == agent["key_values"][key]


def test_onboarding_twice_409(client):
    assert client.post("/api/onboarding", json=PROFILE).status_code == 201
    res = client.post("/api/onboarding", json=PROFILE)
    assert res.status_code == 409
    assert res.json() == {"detail": "agent_exists"}


def test_onboarding_bad_enum_422(client):
    res = client.post("/api/onboarding", json={**PROFILE, "risk": "yolo"})
    assert res.status_code == 422
    assert client.get("/api/agent").json() == {"agent": None}


def test_harness_null_before_onboarding(client):
    res = client.get("/api/agent/harness")
    assert res.status_code == 200
    assert res.json() == {"harness": None, "settings": {"auto_apply": False}}  # S5c 형제 키 (D55)


def test_harness_after_onboarding(client):
    client.post("/api/onboarding", json=PROFILE)
    agent = client.get("/api/agent").json()["agent"]
    res = client.get("/api/agent/harness")
    assert res.status_code == 200
    harness = res.json()["harness"]

    files = harness.pop("files")
    harness.pop("locked")
    assert set(files) == set(harness_builder.TEMPLATE_FILES)
    assert all("${" not in text for text in files.values())
    assert files == harness_builder.build_files(PROFILE)  # 저장 텍스트 그대로
    assert harness == agent  # version·created_at·profile·key_values·basis 동일, meta 원본 노출 없음


def test_harness_locked_from_guardrails(client):
    """D21: 잠긴 설정은 guardrails/defaults.yaml에서. loss_limit 키가 없으면 null."""
    client.post("/api/onboarding", json=PROFILE)
    harness = client.get("/api/agent/harness").json()["harness"]
    assert harness["locked"] == {"mode": "paper", "loss_limit": None}
    assert "locked" not in client.get("/api/agent").json()["agent"]


def test_basis_snapshot_survives_rule_change(client, monkeypatch):
    created = client.post("/api/onboarding", json=PROFILE).json()["agent"]

    monkeypatch.setitem(
        harness_builder.BASE_BY_RISK,
        "conservative",
        {"max_positions": 9, "position_size_pct": 99, "stop_loss_pct": 9},
    )
    monkeypatch.setitem(harness_builder.SIZE_ADJ_BY_EXPERIENCE, "beginner", 7)
    assert harness_builder.basis(PROFILE) != created["basis"]  # 규칙은 실제로 바뀜

    for path, key in (("/api/agent", "agent"), ("/api/agent/harness", "harness")):
        now = client.get(path).json()[key]
        assert now["basis"] == created["basis"]
        assert now["key_values"] == created["key_values"]
        assert now["profile"] == created["profile"]


def test_init_db_rejects_old_schema(tmp_path, monkeypatch):
    path = tmp_path / "s1.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL,
          experience TEXT, risk TEXT, market TEXT);
        CREATE TABLE harness_versions (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL,
          version INTEGER NOT NULL, parent_id INTEGER, source TEXT NOT NULL,
          files TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE (user_id, version));
        """
    )
    conn.close()
    monkeypatch.setenv("AUTOTRADE_DB", str(path))
    with pytest.raises(RuntimeError, match="D18"):
        db.init_db()


def test_init_db_sets_schema_version(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "new.db"))
    db.init_db()
    db.init_db()  # 두 번째 시작도 통과
    conn = db.connect()
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    finally:
        conn.close()


# --- S3a: docs/steps/S3a.arch.md 10절 케이스 11~18 ---
import ast
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import guardrails, prices
from app.main import app

APP_DIR = Path(__file__).resolve().parents[1] / "app"
US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%
OLD_STRATEGY = """# S3a 이전 템플릿 (entry·universe.pick 없음)
profile: {experience: intermediate, risk: balanced, market: us}
universe: {market: us, currency: USD}
portfolio:
  max_positions: 4
  position_size_pct: 15
  stop_loss_pct: 7
"""


def _runs_count():
    conn = db.connect()
    try:
        return conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
    finally:
        conn.close()


def test_run_spec_numbers_and_repeat(client):
    client.post("/api/onboarding", json=US_EXPERT)
    res = client.post("/api/runs")
    assert res.status_code == 201
    run = res.json()["run"]
    assert run["summary"] == {"final_krw": 10_083_427, "pnl_krw": 83_427, "pnl_pct": 0.83, "gross_final_krw": 10_109_900,
        "costs_krw": {"commission": 17_472, "fx": 8_737, "sec_fee": 246, "taf": 18, "total": 26_473}}  # L1d 가짜 정답
    assert run["engine_version"] == 2
    assert run["symbols"] == [
        {"code": "AAPL", "name": "Apple", "stopped_on": None},
        {"code": "NVDA", "name": "NVIDIA", "stopped_on": "2025-01-07"},  # 01-06 종가 판단 → 01-07 시가 매도
        {"code": "MSFT", "name": "Microsoft", "stopped_on": None},
    ]
    assert run["strategy"] == {"max_positions": 3, "position_size_pct": 30, "stop_loss_pct": 10,
                               "entry": "first_day_equal", "pick": "market_cap_top"}
    assert run["harness_version"] == 1 and run["market"] == "us" and run["price_source"] == "fake"
    assert run["period"] == {"start": "2025-01-02", "end": "2025-12-31"} and run["capital_krw"] == 10_000_000
    assert run["evaluated_on"] == "2025-01-08"  # 픽스처 마지막 거래일. period.end가 아니다

    again = client.post("/api/runs")
    assert again.status_code == 201
    assert again.json()["run"]["summary"] == run["summary"]
    assert again.json()["run"]["id"] > run["id"]  # 매번 새 행
    assert _runs_count() == 10  # 실행 1번 = 5개 해 (L1e4)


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


def test_import_boundaries():
    for name in ("backtest.py", "harness_builder.py"):
        assert not [n for n in _imports(APP_DIR / name) if "guardrails" in n], name
    assert not [n for n in _imports(APP_DIR / "backtest.py") if any(x in n for x in ("prices", "db", "runs"))]
    for path in (APP_DIR / "guardrails").glob("*.py"):
        assert not [n for n in _imports(path) if "backtest" in n or "harness_builder" in n], path.name


# S5a (D51·D52, S5a.arch.md 7절): 생성기는 가드레일·저장을 모르고, 가드레일은 생성기·제안을 모른다
PROPOSER_FORBIDDEN = ("guardrails", "db", "runs", "prices", "proposals", "versions", "user_settings", "sqlite3")
GUARDRAILS_FORBIDDEN = ("proposer", "proposals", "runs", "versions", "user_settings")


def test_import_boundaries_proposals():
    names = _imports(APP_DIR / "proposer.py")
    assert "backtest" in names or ".backtest" in names or any(n.endswith("backtest") for n in names)
    assert not [n for n in names if any(x in n for x in PROPOSER_FORBIDDEN)], names
    for path in (APP_DIR / "guardrails").glob("*.py"):
        assert not [n for n in _imports(path) if any(x in n for x in GUARDRAILS_FORBIDDEN)], path.name
    writers = sorted(p.name for p in APP_DIR.rglob("*.py") if "INSERT INTO proposal_events" in p.read_text("utf-8"))
    assert writers == ["proposals.py", "versions.py"]  # versions.py = 만료 (D54)
    # S5b: 새 버전 INSERT는 진단(routes.py)과 versions.append() 한 곳뿐 (D54)
    hv_writers = sorted(p.name for p in APP_DIR.rglob("*.py") if "INSERT INTO harness_versions" in p.read_text("utf-8"))
    assert hv_writers == ["routes.py", "versions.py"]
    # versions.py는 생성기·엔진·가드레일을 모른다
    assert not [n for n in _imports(APP_DIR / "versions.py")
                if any(x in n for x in ("proposer", "backtest", "guardrails", "runs", "proposals"))]


def test_latest_run_before_and_after(client):
    client.post("/api/onboarding", json=US_EXPERT)
    res = client.get("/api/runs/latest")
    assert res.status_code == 200
    assert res.json() == {"run": None, "conditions": guardrails.backtest()}
    assert res.json()["conditions"] == {"period": {"start": "2025-01-02", "end": "2025-12-31"},
                                        "capital_krw": 10_000_000}
    client.post("/api/runs")
    last = client.post("/api/runs").json()["run"]
    assert client.get("/api/runs/latest").json()["run"] == last


def test_run_without_agent_409(client):
    res = client.post("/api/runs")
    assert res.status_code == 409
    assert res.json() == {"detail": "no_agent"}


def test_run_old_strategy_409(client):
    files = {**harness_builder.build_files(US_EXPERT), "strategy.yaml": OLD_STRATEGY}
    conn = db.connect()
    with conn:
        conn.execute(
            "INSERT INTO harness_versions (user_id, version, parent_id, source, files, meta, created_at)"
            " VALUES (1, 1, NULL, 'onboarding', ?, ?, ?)",
            (json.dumps(files), json.dumps({"profile": US_EXPERT, "basis": {}}), db.utc_now()),
        )
    conn.close()
    res = client.post("/api/runs")
    assert res.status_code == 409
    assert res.json() == {"detail": "strategy_invalid"}
    assert _runs_count() == 0


def test_run_prices_unavailable_503(client, tmp_path):
    def offline(code, start, end):
        raise ConnectionError("offline")

    cache = tmp_path / "prices"
    app.dependency_overrides[prices.price_source] = lambda: prices.FdrPrices(
        cache, fetch=offline, fetch_bars=offline, fetch_fx=offline)
    try:
        client.post("/api/onboarding", json=US_EXPERT)
        res = client.post("/api/runs")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 503
    assert res.json() == {"detail": "prices_unavailable"}
    assert _runs_count() == 0
    assert not cache.exists() or not any(p.is_file() for p in cache.rglob("*"))


def test_fake_mode_requires_separate_db(monkeypatch):
    monkeypatch.delenv("AUTOTRADE_DB", raising=False)
    monkeypatch.setenv("AUTOTRADE_PRICES", "fake")
    with pytest.raises(RuntimeError, match="AUTOTRADE_DB"):
        with TestClient(app):
            pass


def test_universe_snapshot_and_fixture():
    cond = guardrails.backtest()
    fixture = json.loads(prices.FIXTURE_PATH.read_text(encoding="utf-8"))
    for market in ("kr", "us"):
        uni = guardrails.universe(market)
        assert uni["as_of"] == cond["period"]["start"]
        assert len(uni["symbols"]) == 10
        assert all(isinstance(s["code"], str) for s in uni["symbols"])
        top5 = [s["code"] for s in uni["symbols"][:5]]
        assert set(top5) <= set(fixture["closes"][market])


def test_run_evaluated_on_is_last_trading_day(client):
    """끝까지 들고 있던 종목의 날짜는 period.end가 아니라 실제 마지막 거래일 (QA 반려 S3a-1)."""
    client.post("/api/onboarding", json={"experience": "beginner", "risk": "conservative", "market": "kr"})
    run = client.post("/api/runs").json()["run"]
    assert run["period"]["end"] == "2025-12-31"
    assert run["evaluated_on"] == "2025-01-08"  # 가짜 픽스처 끝. 국내 실제 시세면 12-30
    assert client.get("/api/runs/latest").json()["run"]["evaluated_on"] == "2025-01-08"
    held = [s for s in run["symbols"] if s["stopped_on"] is None]
    assert [s["code"] for s in held] == ["207940", "005380"]  # 4·5위 평평 → 끝까지 보유


# --- S4: trades 응답, GET /api/runs/{id} (D39) ---

def _trade_view(t):
    return (t["date"], t["code"], t["action"], t["price"], t["amount_krw"])


def test_run_trades_spec_numbers(client):
    """가짜 시세 + 미국 숙련·공격: 6건, 순번 = 배열 인덱스, 저장값 그대로 (S4 스펙 ①, 엔진 v2 숫자)."""
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    trades = run["trades"]
    assert [_trade_view(t) for t in trades] == [
        ("2025-01-03", "AAPL", "buy", 100.0, 2_944_410),
        ("2025-01-03", "NVDA", "buy", 50.0, 2_944_410),
        ("2025-01-03", "MSFT", "buy", 200.0, 2_804_200),
        ("2025-01-07", "NVDA", "stop", 45.0, 2_623_074),
        ("2025-01-08", "AAPL", "end", 120.0, 3_572_926),
        ("2025-01-08", "MSFT", "end", 182.0, 2_580_447),
    ]
    assert trades[0]["reason"] == {"entry": "first_day_equal", "position_size_pct": 30, "budget_krw": 3_000_000}
    assert trades[3]["reason"] == {"entry_price": 50.0, "stop_loss_pct": 10, "threshold": 45.0,
                                   "signal_close": 45.0}
    assert trades[3]["signal_date"] == "2025-01-06" and trades[3]["fx_rate"] == 1390.0
    assert trades[4]["reason"] == {} and trades[4]["virtual"] is True

    conn = db.connect()
    try:
        stored = json.loads(conn.execute("SELECT trades FROM runs WHERE id = ?", (run["id"],)).fetchone()[0])
    finally:
        conn.close()
    assert trades == stored
    assert client.get("/api/runs/latest").json()["run"]["trades"] == stored


def test_run_by_id_keeps_old_run(client):
    client.post("/api/onboarding", json=US_EXPERT)
    first = client.post("/api/runs").json()["run"]
    second = client.post("/api/runs").json()["run"]
    res = client.get(f"/api/runs/{first['id']}")
    assert res.status_code == 200
    assert res.json() == {"run": first}  # 다시 돌려도 옛 실행 그대로
    assert client.get(f"/api/runs/{second['id']}").json() == {"run": second}
    assert client.get("/api/runs/latest").json()["run"]["id"] == second["id"]


def test_run_by_id_missing_is_null(client):
    assert client.get("/api/runs/1").json() == {"run": None}  # 진단 전
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    res = client.get(f"/api/runs/{run['id'] + 1}")
    assert res.status_code == 200 and res.json() == {"run": None}


def test_run_by_id_other_user_is_null(client):
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    conn = db.connect()
    try:
        with conn:
            conn.execute("INSERT INTO users (id, created_at) VALUES (2, ?)", (db.utc_now(),))
            conn.execute("UPDATE runs SET user_id = 2 WHERE id = ?", (run["id"],))  # 테스트 DB에서만
    finally:
        conn.close()
    res = client.get(f"/api/runs/{run['id']}")
    assert res.status_code == 200 and res.json() == {"run": None}
