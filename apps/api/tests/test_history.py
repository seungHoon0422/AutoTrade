"""S6a 변경 이력 GET /api/agent/history (docs/steps/S6a.spec.md QA 7, S5a.arch.md 6절)."""
import json

from app import db

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%
KR_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "kr"}  # 3종목·30%·손절 8%


def _q(sql, args=()):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _history(client):
    res = client.get("/api/agent/history")
    assert res.status_code == 200
    return res.json()["versions"]


def _us_approved(client):
    """미국 수동: 진단 → 1,003만 원 → 검증 → 승인 → 973만 원."""
    client.post("/api/onboarding", json=US_EXPERT)
    run1 = client.post("/api/runs").json()["run"]
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/validate")
    assert client.post(f"/api/proposals/{p['id']}/approve").status_code == 200
    run2 = client.post("/api/runs").json()["run"]
    return run1, run2, client.get("/api/proposals/latest").json()


def test_no_agent_empty(client):
    assert client.get("/api/agent/history").json() == {"versions": []}


def test_onboarding_only(client):
    client.post("/api/onboarding", json=US_EXPERT)
    [item] = _history(client)
    created = _q("SELECT created_at FROM harness_versions")[0][0]
    assert item == {
        "version": 1, "created_at": created, "source": "onboarding", "by": None, "changes": [],
        "key_values": {"max_positions": 3, "position_size_pct": 30, "stop_loss_pct": 10},
        "rollback_to": None, "proposal": None, "after": None,
    }


def test_us_manual_approved(client):
    run1, run2, _ = _us_approved(client)
    v2, v1 = _history(client)  # 최신순
    assert [v2["version"], v1["version"]] == [2, 1]

    assert v2["source"] == "proposal" and v2["by"] == "user"
    assert v2["changes"] == [{"key": "stop_loss_pct", "from": 10, "to": 12}]
    assert v2["key_values"] == {"max_positions": 3, "position_size_pct": 30, "stop_loss_pct": 12}
    assert v2["rollback_to"] is None
    p = v2["proposal"]
    assert set(p) == {"id", "problem", "steps", "evidence", "validation"}
    stored = json.loads(_q("SELECT body FROM proposals WHERE id = ?", (p["id"],))[0][0])
    assert p["steps"] == stored["steps"] and p["problem"] == stored["problem"]  # 저장 글자 그대로
    assert [s["kind"] for s in p["steps"]] == ["checked", "found", "so"]
    assert p["evidence"] == [{"run_id": run1["id"], "t": p["evidence"][0]["t"], "date": "2025-01-07"}]
    assert run1["trades"][p["evidence"][0]["t"]]["action"] == "stop"
    assert p["validation"]["current"] == {"final_krw": 10_083_427, "pnl_krw": 83_427, "pnl_pct": 0.83}
    assert p["validation"]["proposed"] == {"final_krw": 9_842_297, "pnl_krw": -157_703, "pnl_pct": -1.58}
    # 바꾼 뒤 결과 = v2로 돌린 모의매매 (검증 실행 아님)
    assert v2["after"] == {"run_id": run2["id"], "final_krw": 9_842_297, "pnl_krw": -157_703,
                           "pnl_pct": -1.58, "period_start": "2025-01-02"}
    assert v2["after"]["run_id"] != p["validation"]["run_id"]

    assert v1["source"] == "onboarding" and v1["by"] is None and v1["changes"] == [] and v1["proposal"] is None
    assert v1["key_values"]["stop_loss_pct"] == 10
    assert v1["after"]["run_id"] == run1["id"] and v1["after"]["final_krw"] == 10_083_427


def test_after_excludes_validation(client):
    """검증 실행은 기준 버전(v1)에 붙지만 after는 kind='backtest'만 본다."""
    client.post("/api/onboarding", json=US_EXPERT)
    run1 = client.post("/api/runs").json()["run"]
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/validate")
    v_run = _q("SELECT id, harness_version_id FROM runs WHERE kind = 'validation'")[0]
    assert v_run["harness_version_id"] == _q("SELECT id FROM harness_versions")[0][0]
    [v1] = _history(client)
    assert v1["after"]["run_id"] == run1["id"] and v1["after"]["final_krw"] == 10_083_427
    # 승인 직후, 새 규칙으로 아직 안 돌림 → after null
    client.post(f"/api/proposals/{p['id']}/approve")
    v2, v1 = _history(client)
    assert v2["after"] is None and v1["after"]["run_id"] == run1["id"]


def test_after_latest_backtest(client):
    client.post("/api/onboarding", json=US_EXPERT)
    client.post("/api/runs")
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/reject")
    last = client.post("/api/runs").json()["run"]
    [v1] = _history(client)
    assert v1["after"]["run_id"] == last["id"]


def test_rejected_not_in_history(client):
    client.post("/api/onboarding", json=US_EXPERT)
    client.post("/api/runs")
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/reject")
    items = _history(client)
    assert [i["version"] for i in items] == [1] and items[0]["proposal"] is None


def test_kr_auto_applied_held_not_in_history(client):
    client.post("/api/onboarding", json=KR_EXPERT)
    client.put("/api/settings/auto-apply", json={"enabled": True})
    run1 = client.post("/api/runs").json()["run"]  # 916만 원 → 자동 적용 v2
    v2, v1 = _history(client)
    assert v2["by"] == "auto" and v2["source"] == "proposal" and v2["after"] is None
    assert v2["changes"] == [{"key": "stop_loss_pct", "from": 8, "to": 10}]
    assert v2["proposal"]["validation"]["current"]["final_krw"] == 9_145_329
    assert v2["proposal"]["validation"]["proposed"]["final_krw"] == 10_013_749
    assert v1["after"]["run_id"] == run1["id"] and v1["after"]["final_krw"] == 9_145_329

    run2 = client.post("/api/runs").json()["run"]  # v2로 1,003만 원 → 10 → 12 보류
    assert client.get("/api/proposals/latest").json()["proposal"]["status"] == "held"
    items = _history(client)
    assert [i["version"] for i in items] == [2, 1]  # 보류 제안은 줄이 없다
    assert items[0]["after"]["run_id"] == run2["id"] and items[0]["after"]["final_krw"] == 10_013_749


def test_held_then_user_approved_is_user(client):
    client.post("/api/onboarding", json=US_EXPERT)
    client.put("/api/settings/auto-apply", json={"enabled": True})
    client.post("/api/runs")
    p = client.get("/api/proposals/latest").json()["proposal"]
    assert p["status"] == "held"
    client.post(f"/api/proposals/{p['id']}/approve")
    v2, _ = _history(client)
    assert v2["by"] == "user" and v2["proposal"]["validation"]["proposed"]["final_krw"] == 9_842_297


def test_others_not_visible(client):
    _us_approved(client)
    conn = db.connect()
    try:
        with conn:
            conn.execute("INSERT INTO users (id, created_at) VALUES (2, ?)", (db.utc_now(),))
            conn.execute("UPDATE harness_versions SET user_id = 2 WHERE version = 2")
    finally:
        conn.close()
    items = _history(client)
    assert [i["version"] for i in items] == [1]
    # 남의 제안·실행은 붙지 않는다
    conn = db.connect()
    try:
        with conn:
            conn.execute("UPDATE harness_versions SET user_id = 1 WHERE version = 2")
            conn.execute("UPDATE proposals SET user_id = 2")
            conn.execute("UPDATE runs SET user_id = 2")
    finally:
        conn.close()
    v2, v1 = _history(client)
    assert v2["proposal"] is None and v2["after"] is None and v1["after"] is None


def test_history_read_only(client):
    _us_approved(client)
    tables = ("harness_versions", "runs", "proposals", "proposal_events", "auto_apply_log")
    before = {t: [tuple(r) for r in _q(f"SELECT * FROM {t}")] for t in tables}
    _history(client)
    _history(client)
    assert {t: [tuple(r) for r in _q(f"SELECT * FROM {t}")] for t in tables} == before
