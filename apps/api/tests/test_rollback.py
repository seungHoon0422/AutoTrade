"""S6b 되돌리기 POST /api/agent/rollback (docs/steps/S6b.spec.md QA 4·5·8, S5a.arch.md 5절)."""
import json

import pytest

from app import db

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 손절 10%


def _q(sql, args=()):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _rows():
    return [dict(r) for r in _q("SELECT * FROM harness_versions ORDER BY version")]


def _us_approved(client):
    """미국 수동: 진단 → 1,003만 원 → 검증 → 승인 v2 → 973만 원 (→ 열린 제안 12% → 14%)."""
    client.post("/api/onboarding", json=US_EXPERT)
    client.post("/api/runs")
    p = client.get("/api/proposals/latest").json()["proposal"]
    client.post(f"/api/proposals/{p['id']}/validate")
    assert client.post(f"/api/proposals/{p['id']}/approve").status_code == 200
    run2 = client.post("/api/runs").json()["run"]
    assert run2["summary"]["final_krw"] == 9_842_297
    return client.get("/api/proposals/latest").json()["proposal"]


def test_rollback_copies_files(client):
    open_p = _us_approved(client)
    assert open_p["status"] == "pending" and open_p["change"] == {"key": "stop_loss_pct", "from": 12, "to": 14}
    before = _rows()
    switch_log = _q("SELECT COUNT(*) FROM auto_apply_log")[0][0]

    res = client.post("/api/agent/rollback", json={"to_version": 1})
    assert res.status_code == 201
    agent = res.json()["agent"]
    assert agent["version"] == 3 and agent["key_values"]["stop_loss_pct"] == 10

    v1, v2, v3 = rows = _rows()
    assert len(rows) == 3
    assert [v1, v2] == before  # 기존 행 글자 그대로 (D8)
    assert v3["files"] == v1["files"]  # 글자 그대로 (D54)
    assert v3["source"] == "rollback" and v3["parent_id"] == v2["id"]
    m1 = json.loads(v1["meta"])
    assert json.loads(v3["meta"]) == {"profile": m1["profile"], "basis": m1["basis"], "rollback_to": 1, "by": "user"}

    # 열린 제안 만료 (append 같은 트랜잭션), 승인 불가
    p = client.get("/api/proposals/latest").json()["proposal"]
    assert p["id"] == open_p["id"] and p["status"] == "expired" and p["decided"]["by"] == "auto"
    [ev] = _q("SELECT detail FROM proposal_events WHERE proposal_id = ?", (open_p["id"],))
    assert json.loads(ev[0]) == {"reason": "version_changed", "version": 3}
    assert client.post(f"/api/proposals/{open_p['id']}/approve").json() == {"detail": "not_open"}
    assert _q("SELECT COUNT(*) FROM auto_apply_log")[0][0] == switch_log

    # 되돌린 규칙으로 돌리면 처음 규칙과 같은 금액
    run3 = client.post("/api/runs").json()["run"]
    assert run3["harness_version"] == 3 and run3["summary"]["final_krw"] == 10_083_427


def test_rollback_no_agent_409(client):
    res = client.post("/api/agent/rollback", json={"to_version": 1})
    assert res.status_code == 409 and res.json() == {"detail": "no_agent"}


def test_rollback_invalid_target_409(client):
    _us_approved(client)
    for to in (2, 9, 0, -1):  # 지금 버전, 없는 버전
        res = client.post("/api/agent/rollback", json={"to_version": to})
        assert res.status_code == 409 and res.json() == {"detail": "invalid_target"}, to
    # 남의 버전: 다른 사용자 v5는 내 v5가 아니다 (테스트 DB에서만 직접 넣음)
    conn = db.connect()
    try:
        with conn:
            conn.execute("INSERT INTO users (id, created_at) VALUES (2, ?)", (db.utc_now(),))
            v1 = conn.execute("SELECT files, meta FROM harness_versions WHERE version = 1").fetchone()
            conn.execute(
                "INSERT INTO harness_versions (user_id, version, parent_id, source, files, meta, created_at)"
                " VALUES (2, 5, NULL, 'onboarding', ?, ?, ?)",
                (v1["files"], v1["meta"], db.utc_now()),
            )
    finally:
        conn.close()
    res = client.post("/api/agent/rollback", json={"to_version": 5})
    assert res.status_code == 409 and res.json() == {"detail": "invalid_target"}
    assert len(_q("SELECT 1 FROM harness_versions WHERE user_id = 1")) == 2


def test_rollback_no_change_409(client):
    _us_approved(client)
    assert client.post("/api/agent/rollback", json={"to_version": 1}).status_code == 201
    before = _rows()
    res = client.post("/api/agent/rollback", json={"to_version": 1})  # v3 = v1 files
    assert res.status_code == 409 and res.json() == {"detail": "no_change"}
    assert _rows() == before
    # 다른 지난 버전으로는 된다: v2(12%) → v4
    res = client.post("/api/agent/rollback", json={"to_version": 2})
    assert res.status_code == 201 and res.json()["agent"]["key_values"]["stop_loss_pct"] == 12
    assert _rows()[3]["files"] == _rows()[1]["files"]


@pytest.mark.parametrize("body", [{"to_version": "1"}, {"to_version": True}, {"to_version": 1.0}, {},
                                  {"to_version": 1, "by": "auto"}, {"target_version": 1}])
def test_rollback_strict_input_422(client, body):
    _us_approved(client)
    res = client.post("/api/agent/rollback", json=body)
    assert res.status_code == 422
    assert len(_rows()) == 2


def test_history_rollback_row(client):
    _us_approved(client)
    client.post("/api/agent/rollback", json={"to_version": 1})
    items = client.get("/api/agent/history").json()["versions"]
    assert [i["version"] for i in items] == [3, 2, 1]
    top = items[0]
    assert top["source"] == "rollback" and top["by"] == "user" and top["rollback_to"] == 1
    assert top["changes"] == [{"key": "stop_loss_pct", "from": 12, "to": 10}]  # 부모(v2)와 비교
    assert top["key_values"] == items[2]["key_values"]
    assert top["proposal"] is None and top["after"] is None
    assert items[1]["after"]["final_krw"] == 9_842_297 and items[2]["after"]["final_krw"] == 10_083_427

    run3 = client.post("/api/runs").json()["run"]
    top = client.get("/api/agent/history").json()["versions"][0]
    assert top["after"]["run_id"] == run3["id"] and top["after"]["final_krw"] == 10_083_427
