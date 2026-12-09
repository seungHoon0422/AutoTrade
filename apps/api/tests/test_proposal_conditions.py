"""L1f 후속: 근거 실행의 계산 조건이 지금과 다른 제안 (v1 근거 등).
응답 플래그 same_conditions, 승인 409 conditions_changed, 자동 적용 안 함. 거절은 된다."""
import json

import pytest

from app import db, prices, proposals, runs, user_settings

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%
KR_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "kr"}


def _q(sql, args=()):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _count(table, where="1"):
    return _q(f"SELECT COUNT(*) FROM {table} WHERE {where}")[0][0]


def _latest(client):
    return client.get("/api/proposals/latest").json()["proposal"]


def _proposal(client, profile=US_EXPERT):
    client.post("/api/onboarding", json=profile)
    assert client.post("/api/runs").status_code == 201
    return _latest(client)


def _set_evidence_inputs(change):
    """근거 실행(제안의 evidence_run_id) inputs를 바꾼다. 테스트 DB에서만."""
    conn = db.connect()
    try:
        with conn:
            row = conn.execute(
                "SELECT r.id, r.inputs FROM proposals p JOIN runs r ON r.id = p.evidence_run_id"
            ).fetchone()
            inputs = json.loads(row["inputs"])
            change(inputs)
            conn.execute("UPDATE runs SET inputs = ? WHERE id = ?", (json.dumps(inputs), row["id"]))
    finally:
        conn.close()


def _to_v1(inputs):
    """엔진 v1 근거 실행처럼 (키·구간·묶음 없음)."""
    for key in ("conditions_key", "window", "fill", "quantity", "fx", "costs", "batch"):
        inputs.pop(key)
    inputs["engine_version"] = 1


def _other_key(inputs):
    inputs["conditions_key"] = "sha256:" + "0" * 64


# --- 응답 플래그 ---

def test_flag_true_for_fresh_proposal(client):
    p = _proposal(client)
    assert p["same_conditions"] is True
    assert client.get("/api/home").json()["proposal"]["same_conditions"] is True
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 201 and res.json()["proposal"]["same_conditions"] is True
    assert "conditions_key" not in p  # 키는 응답에 넣지 않는다


@pytest.mark.parametrize("change", [_to_v1, _other_key])
def test_flag_false_in_latest_and_home(client, change):
    _proposal(client)
    _set_evidence_inputs(change)
    assert _latest(client)["same_conditions"] is False
    assert client.get("/api/home").json()["proposal"]["same_conditions"] is False


# --- 승인 409 ---

@pytest.mark.parametrize("change", [_to_v1, _other_key])
def test_approve_conditions_changed_409(client, change):
    """옛 조건으로 검증까지 끝난 제안도 지금 조건과 다르면 승인하지 않는다. 버전·이벤트 그대로."""
    p = _proposal(client)
    assert client.post(f"/api/proposals/{p['id']}/validate").status_code == 201
    _set_evidence_inputs(change)
    versions_before = _count("harness_versions")
    res = client.post(f"/api/proposals/{p['id']}/approve")
    assert res.status_code == 409 and res.json() == {"detail": "conditions_changed"}
    assert _count("harness_versions") == versions_before and _count("proposal_events") == 0
    after = _latest(client)
    assert after["status"] == "pending" and after["validation"] is not None  # 옛 기록은 그대로


def test_reject_still_works_when_conditions_changed(client):
    p = _proposal(client)
    _set_evidence_inputs(_to_v1)
    res = client.post(f"/api/proposals/{p['id']}/reject")
    assert res.status_code == 200
    body = res.json()["proposal"]
    assert body["status"] == "rejected" and body["same_conditions"] is False


# --- 자동 적용 안 함 ---

def test_auto_apply_skips_when_conditions_changed(client):
    """스위치가 켜져 있어도 조건이 다른 제안은 검증·적용·보류 없이 pending 그대로."""
    p = _proposal(client, KR_EXPERT)  # 스위치 꺼진 채 pending
    _set_evidence_inputs(_other_key)
    conn = db.connect()
    try:
        user_settings.set_auto_apply(conn, 1, True)
        proposals.auto_apply(conn, 1, p["id"], prices.FakePrices())
    finally:
        conn.close()
    assert _count("runs", "kind = 'validation'") == 0
    assert _count("proposal_events") == 0 and _count("harness_versions") == 1
    assert _latest(client)["status"] == "pending"


def test_auto_commit_refuses_when_conditions_changed(client):
    """검증이 이미 붙은 제안도 자동 적용 커밋 단계에서 막힌다 (같은 _commit)."""
    p = _proposal(client, KR_EXPERT)
    assert client.post(f"/api/proposals/{p['id']}/validate").status_code == 201
    _set_evidence_inputs(_to_v1)
    conn = db.connect()
    try:
        with pytest.raises(runs.ConditionsChanged):
            proposals._commit(conn, 1, p["id"], by="auto", status="auto_applied", detail={},
                              price_source="fake")
    finally:
        conn.close()
    assert _count("proposal_events") == 0 and _count("harness_versions") == 1
