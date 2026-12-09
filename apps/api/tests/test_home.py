"""S8 홈 GET /api/home (docs/steps/S8.spec.md API, QA 6·7). 읽기만, 기존 조회 함수 재사용."""
import json

from app import db, proposals, runs, versions

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%
KR_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "kr"}  # 손절 8%
KEYS = {"agent", "settings", "run", "conditions", "equity", "proposal", "last_change"}


def _q(sql, args=()):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _home(client):
    res = client.get("/api/home")
    assert res.status_code == 200
    body = res.json()
    assert set(body) == KEYS
    return body


def _all_rows():
    tables = [r[0] for r in _q("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    return {t: [tuple(r) for r in _q(f"SELECT * FROM {t}")] for t in tables}


def test_no_agent(client):
    assert _home(client) == {"agent": None, "settings": {"auto_apply": False}, "run": None, "conditions": None,
                             "equity": None, "proposal": None, "last_change": None}


def test_onboarding_only_no_run(client):
    client.post("/api/onboarding", json=US_EXPERT)
    body = _home(client)
    assert body["agent"] == client.get("/api/agent").json()["agent"]
    assert body["settings"] == {"auto_apply": False}
    latest = client.get("/api/runs/latest").json()
    assert body["run"] is None and body["conditions"] == latest["conditions"]
    assert body["equity"] is None and body["proposal"] is None
    assert body["last_change"] is None  # 진단뿐


def test_after_run_same_as_each_api(client):
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    body = _home(client)
    assert body["agent"] == client.get("/api/agent").json()["agent"]
    latest = client.get("/api/runs/latest").json()
    assert body["run"] == latest["run"] == run and body["conditions"] == latest["conditions"]
    assert "equity" not in body["run"]  # Run 모양은 그대로, equity는 형제 키
    stored = json.loads(_q("SELECT equity FROM runs WHERE id = ?", (run["id"],))[0][0])
    assert body["equity"] == stored and body["equity"][-1][0] == run["evaluated_on"]
    assert body["run"]["summary"] == {"final_krw": 10_083_427, "pnl_krw": 83_427, "pnl_pct": 0.83, "gross_final_krw": 10_109_900,
        "costs_krw": {"commission": 17_472, "fx": 8_737, "sec_fee": 246, "taf": 18, "total": 26_473}}
    # 열린 제안 (손절 10% → 12%)
    assert body["proposal"] == client.get("/api/proposals/latest").json()["proposal"]
    assert body["proposal"]["status"] == "pending"
    assert body["proposal"]["change"] == {"key": "stop_loss_pct", "from": 10, "to": 12}
    assert body["last_change"] is None


def test_approved_then_rollback(client):
    client.post("/api/onboarding", json=US_EXPERT)
    run1 = client.post("/api/runs").json()["run"]
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/validate")
    client.post(f"/api/proposals/{p['id']}/approve")
    body = _home(client)
    v2 = client.get("/api/agent/history").json()["versions"][0]
    assert body["last_change"] == {"version": 2, "created_at": v2["created_at"], "source": "proposal",
                                   "by": "user", "changes": [{"key": "stop_loss_pct", "from": 10, "to": 12}],
                                   "rollback_to": None}
    assert body["proposal"]["status"] == "approved"
    # 규칙이 바뀐 뒤 아직 안 돌림: 옛 실행 그대로, 버전이 다름
    assert body["run"]["id"] == run1["id"] and body["run"]["harness_version"] == 1
    assert body["agent"]["version"] == 2 and body["agent"]["key_values"]["stop_loss_pct"] == 12

    run2 = client.post("/api/runs").json()["run"]
    body = _home(client)
    assert body["run"]["id"] == run2["id"] and body["run"]["summary"]["final_krw"] == 9_842_297
    assert body["proposal"]["status"] == "pending" and body["proposal"]["change"]["to"] == 14

    assert client.post("/api/agent/rollback", json={"to_version": 1}).status_code == 201
    body = _home(client)
    assert body["last_change"]["source"] == "rollback" and body["last_change"]["rollback_to"] == 1
    assert body["last_change"]["by"] == "user" and body["last_change"]["version"] == 3
    assert body["proposal"]["status"] == "expired"
    assert body["agent"]["key_values"]["stop_loss_pct"] == 10


def test_kr_auto_applied(client):
    client.post("/api/onboarding", json=KR_EXPERT)
    client.put("/api/settings/auto-apply", json={"enabled": True})
    client.post("/api/runs")
    body = _home(client)
    assert body["settings"] == {"auto_apply": True}
    assert body["run"]["summary"] == {"final_krw": 9_145_329, "pnl_krw": -854_671, "pnl_pct": -8.55, "gross_final_krw": 9_160_144,
        "costs_krw": {"commission": 2_575, "tax": 12_240, "total": 14_815}}
    assert body["proposal"]["status"] == "auto_applied"
    assert body["last_change"]["by"] == "auto"
    assert body["last_change"]["changes"] == [{"key": "stop_loss_pct", "from": 8, "to": 10}]


def test_partial_failures_are_null(client, monkeypatch):
    client.post("/api/onboarding", json=US_EXPERT)
    client.post("/api/runs")
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/validate")
    client.post(f"/api/proposals/{p['id']}/approve")
    full = _home(client)
    assert full["equity"] and full["proposal"] and full["last_change"]

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(proposals, "latest", boom)
    body = _home(client)
    assert body["proposal"] is None and body["equity"] == full["equity"] and body["last_change"]

    monkeypatch.setattr(runs, "equity_of", boom)
    monkeypatch.setattr(versions, "history", boom)
    body = _home(client)
    assert body["equity"] is None and body["last_change"] is None and body["proposal"] is None
    assert body["agent"] == full["agent"] and body["run"] == full["run"]


def test_main_failure_is_500(client, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    client.post("/api/onboarding", json=US_EXPERT)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(runs, "latest", boom)
    with TestClient(app, raise_server_exceptions=False) as c:
        assert c.get("/api/home").status_code == 500


def test_others_not_visible(client):
    client.post("/api/onboarding", json=US_EXPERT)
    client.post("/api/runs")
    conn = db.connect()
    try:
        with conn:
            conn.execute("INSERT INTO users (id, created_at) VALUES (2, ?)", (db.utc_now(),))
            conn.execute("UPDATE runs SET user_id = 2")  # 테스트 DB에서만
            conn.execute("UPDATE proposals SET user_id = 2")
    finally:
        conn.close()
    body = _home(client)
    assert body["agent"] is not None
    assert body["run"] is None and body["equity"] is None and body["proposal"] is None
    # equity_of도 남의 실행은 None
    run_id = _q("SELECT id FROM runs")[0][0]
    conn = db.connect()
    try:
        assert runs.equity_of(conn, 1, run_id) is None
        assert runs.equity_of(conn, 2, run_id) is not None
    finally:
        conn.close()


def test_validation_run_not_on_home(client):
    """검증 실행은 홈의 run·equity가 아니다 (D53)."""
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/validate")
    body = _home(client)
    assert body["run"]["id"] == run["id"]
    vid = _q("SELECT id FROM runs WHERE kind = 'validation'")[0][0]
    conn = db.connect()
    try:
        assert runs.equity_of(conn, 1, vid) is None
    finally:
        conn.close()


def test_read_only(client):
    client.post("/api/onboarding", json=US_EXPERT)
    client.put("/api/settings/auto-apply", json={"enabled": True})
    client.post("/api/runs")
    client.post("/api/runs")
    before = _all_rows()
    assert sum(len(v) for v in before.values()) > 0
    _home(client)
    _home(client)
    assert _all_rows() == before
