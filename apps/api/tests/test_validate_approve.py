"""S5b 검증과 승인 (docs/steps/S5b.spec.md QA 7, S5a.arch.md 5·6절)."""
import json

import pytest

from app import backtest, db, harness_builder, prices, proposals
from app.main import app

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%


def _q(sql, args=()):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _count(table, where="1"):
    return _q(f"SELECT COUNT(*) FROM {table} WHERE {where}")[0][0]


def _proposal(client):
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    assert run["summary"]["final_krw"] == 10_083_427
    return run, client.get("/api/proposals/latest").json()["proposal"]


def _validated(client):
    run, p = _proposal(client)
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 201, res.text
    return run, res.json()["proposal"]


# --- 검증 ---

def test_validate_numbers(client):
    run, p = _validated(client)
    v = p["validation"]
    assert v["current"] == {"final_krw": 10_083_427, "pnl_krw": 83_427, "pnl_pct": 0.83}
    assert v["proposed"]["final_krw"] == 9_842_297 and v["proposed"]["pnl_krw"] == -157_703
    assert v["proposed"]["pnl_pct"] == -1.58
    assert p["status"] == "pending"
    # 저장: runs에 validation 1행, 기준 버전·제안 id, NVIDIA 1월 7일 종가 판단 → 1월 8일 시가 $40 손절 (엔진 v2)
    rows = _q("SELECT * FROM runs WHERE kind = 'validation'")
    assert len(rows) == 1 and rows[0]["id"] == v["run_id"]
    r = rows[0]
    assert r["proposal_id"] == p["id"] and r["harness_version_id"] == _q("SELECT id FROM harness_versions")[0][0]
    inputs = json.loads(r["inputs"])
    assert inputs["strategy"]["stop_loss_pct"] == 12
    stops = [t for t in json.loads(r["trades"]) if t["action"] == "stop"]
    assert [(t["code"], t["date"], t["price"], t["amount_krw"]) for t in stops] == [
        ("NVDA", "2025-01-08", 40.0, 2_381_944)]
    assert inputs["conditions_key"] == json.loads(_q("SELECT inputs FROM runs WHERE id = ?", (run["id"],))[0][0])[
        "conditions_key"]
    # 새로 불러와도 같음
    assert client.get("/api/proposals/latest").json()["proposal"] == p


def test_validate_twice_409(client):
    _, p = _validated(client)
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 409 and res.json() == {"detail": "already_validated"}
    assert _count("runs", "kind = 'validation'") == 1


def test_validate_conditions_changed_409(client):
    _, p = _proposal(client)
    conn = db.connect()
    try:
        with conn:  # 근거 실행의 엔진 버전만 바꿔 조건이 달라진 상황 (테스트 DB에서만)
            row = conn.execute("SELECT id, inputs FROM runs").fetchone()
            inputs = json.loads(row["inputs"])
            inputs["engine_version"] = "old"
            conn.execute("UPDATE runs SET inputs = ? WHERE id = ?", (json.dumps(inputs), row["id"]))
    finally:
        conn.close()
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 409 and res.json() == {"detail": "conditions_changed"}
    assert _count("runs", "kind = 'validation'") == 0


def _set_evidence_inputs(change):
    conn = db.connect()
    try:
        with conn:  # 테스트 DB에서만
            row = conn.execute("SELECT id, inputs FROM runs").fetchone()
            inputs = json.loads(row["inputs"])
            change(inputs)
            conn.execute("UPDATE runs SET inputs = ? WHERE id = ?", (json.dumps(inputs), row["id"]))
    finally:
        conn.close()


def test_validate_v1_evidence_409(client):
    """엔진 v1 근거 실행 → 조건 다름 (D144, arch 11절 #18)."""
    _, p = _proposal(client)

    def to_v1(inputs):
        for key in ("conditions_key", "window", "fill", "quantity", "fx", "costs"):
            inputs.pop(key)
        inputs["engine_version"] = 1
    _set_evidence_inputs(to_v1)
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 409 and res.json() == {"detail": "conditions_changed"}
    assert _count("runs", "kind = 'validation'") == 0


def test_validate_conditions_key_only_differs_409(client):
    """SAME_CONDITIONS 5개가 같아도 conditions_key(비용 표 등)가 다르면 409 (D144)."""
    _, p = _proposal(client)
    _set_evidence_inputs(lambda inputs: inputs.__setitem__("conditions_key", "sha256:" + "0" * 64))
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 409 and res.json() == {"detail": "conditions_changed"}
    assert _count("runs", "kind = 'validation'") == 0


def test_validate_prices_unavailable_503(client, tmp_path):
    _, p = _proposal(client)

    def offline(code, start, end):
        raise ConnectionError("offline")

    class Offline(prices.FdrPrices):
        name = "fake"  # 시세 소스 조건은 같게, 받기만 실패

    app.dependency_overrides[prices.price_source] = lambda: Offline(
        tmp_path / "prices", fetch=offline, fetch_bars=offline, fetch_fx=offline)
    try:
        res = client.post(f"/api/proposals/{p['id']}/validate")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 503 and res.json() == {"detail": "prices_unavailable"}
    assert _count("runs", "kind = 'validation'") == 0
    assert client.post(f"/api/proposals/{p['id']}/validate").status_code == 201  # 다시 누르면 된다


def test_validate_others_404(client):
    _, p = _proposal(client)
    conn = db.connect()
    try:
        with conn:
            conn.execute("INSERT INTO users (id, created_at) VALUES (2, ?)", (db.utc_now(),))
            conn.execute("UPDATE proposals SET user_id = 2 WHERE id = ?", (p["id"],))
    finally:
        conn.close()
    assert client.post(f"/api/proposals/{p['id']}/validate").status_code == 404
    assert client.post(f"/api/proposals/{p['id']}/approve").status_code == 404
    assert client.post("/api/proposals/99/validate").json() == {"detail": "proposal_not_found"}
    assert _count("runs", "kind = 'validation'") == 0


def test_validate_rejected_409(client):
    _, p = _proposal(client)
    client.post(f"/api/proposals/{p['id']}/reject")
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 409 and res.json() == {"detail": "not_open"}


def test_validation_run_hidden_from_runs(client):
    run, p = _validated(client)
    assert client.get("/api/runs/latest").json()["run"]["id"] == run["id"]
    assert client.get(f"/api/runs/{p['validation']['run_id']}").json() == {"run": None}


# --- 승인 ---

def test_approve_not_validated_409(client):
    _, p = _proposal(client)
    res = client.post(f"/api/proposals/{p['id']}/approve")
    assert res.status_code == 409 and res.json() == {"detail": "not_validated"}
    assert _count("harness_versions") == 1 and _count("proposal_events") == 0


def test_approve_makes_v2(client):
    _, p = _validated(client)
    v1_before = [dict(r) for r in _q("SELECT * FROM harness_versions")]
    res = client.post(f"/api/proposals/{p['id']}/approve")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["proposal"]["status"] == "approved"
    assert body["proposal"]["decided"]["by"] == "user" and body["proposal"]["decided"]["applied_version"] == 2
    assert body["proposal"]["validation"] == p["validation"]
    assert body["agent"]["version"] == 2 and body["agent"]["key_values"]["stop_loss_pct"] == 12
    assert client.get("/api/agent").json()["agent"] == body["agent"]

    rows = _q("SELECT * FROM harness_versions ORDER BY version")
    assert [dict(rows[0])] == v1_before  # v1 행 그대로
    v1, v2 = rows
    assert v2["parent_id"] == v1["id"] and v2["source"] == "proposal"
    meta = json.loads(v2["meta"])
    assert meta == {**json.loads(v1["meta"]), "proposal_id": p["id"], "by": "user"}
    # files 차이는 strategy.yaml 그 한 줄뿐
    f1, f2 = json.loads(v1["files"]), json.loads(v2["files"])
    assert set(f1) == set(f2) and [k for k in f1 if f1[k] != f2[k]] == ["strategy.yaml"]
    changed = [(a, b) for a, b in zip(f1["strategy.yaml"].splitlines(), f2["strategy.yaml"].splitlines()) if a != b]
    assert changed == [("  stop_loss_pct: 10", "  stop_loss_pct: 12")]
    assert len(f1["strategy.yaml"].splitlines()) == len(f2["strategy.yaml"].splitlines())

    ev = _q("SELECT * FROM proposal_events")
    assert len(ev) == 1 and ev[0]["status"] == "approved" and ev[0]["actor"] == "user"
    assert ev[0]["applied_version_id"] == v2["id"]


def test_diagnosis_basis_adds_up_after_approve(client):
    """승인 뒤에도 진단 결과 화면 값은 진단 버전: 결과 = 기본 + 조정 (S5b QA 반려)."""
    _, p = _validated(client)
    v1 = client.get("/api/agent").json()["agent"]
    assert v1["diagnosis"] == {"version": 1, "created_at": v1["created_at"], "key_values": v1["key_values"]}
    assert client.post(f"/api/proposals/{p['id']}/approve").status_code == 200
    agent = client.get("/api/agent").json()["agent"]
    assert agent["version"] == 2 and agent["key_values"]["stop_loss_pct"] == 12
    d = agent["diagnosis"]
    assert d == v1["diagnosis"]  # 버전, 시각, 값 모두 v1 그대로
    for key, b in agent["basis"].items():
        assert d["key_values"][key] == b["base"] + b["adj"], key
    assert d["key_values"]["stop_loss_pct"] == 10


def test_approve_twice_409(client):
    _, p = _validated(client)
    client.post(f"/api/proposals/{p['id']}/approve")
    res = client.post(f"/api/proposals/{p['id']}/approve")
    assert res.status_code == 409 and res.json() == {"detail": "not_open"}
    assert _count("harness_versions") == 2


def test_approve_rejected_409(client):
    _, p = _validated(client)
    client.post(f"/api/proposals/{p['id']}/reject")
    res = client.post(f"/api/proposals/{p['id']}/approve")
    assert res.status_code == 409 and res.json() == {"detail": "not_open"}
    assert _count("harness_versions") == 1


def test_approve_stale_409(client):
    _, p = _validated(client)
    conn = db.connect()
    try:
        with conn:  # 다른 길로 버전이 바뀐 상황: 같은 files로 v2를 직접 넣는다 (만료 행 없이)
            v1 = conn.execute("SELECT * FROM harness_versions").fetchone()
            conn.execute(
                "INSERT INTO harness_versions (user_id, version, parent_id, source, files, meta, created_at)"
                " VALUES (1, 2, ?, 'rollback', ?, ?, ?)",
                (v1["id"], v1["files"], v1["meta"], db.utc_now()),
            )
    finally:
        conn.close()
    res = client.post(f"/api/proposals/{p['id']}/approve")
    assert res.status_code == 409 and res.json() == {"detail": "stale"}
    assert _count("harness_versions") == 2 and _count("proposal_events") == 0


def test_append_expires_other_open(client):
    _, p = _validated(client)
    conn = db.connect()
    try:
        with conn:  # 같은 기준 버전의 다른 열린 제안 하나 (테스트 DB에서만)
            row = conn.execute("SELECT * FROM proposals").fetchone()
            other = {"file": "strategy.yaml", "path": "portfolio.max_positions", "from": 3, "to": 4}
            cur = conn.execute(
                "INSERT INTO proposals (user_id, base_version_id, evidence_run_id, evidence_trades, change, diff,"
                " body, generator, created_at) VALUES (?, ?, ?, ?, ?, '', ?, ?, ?)",
                (row["user_id"], row["base_version_id"], row["evidence_run_id"], row["evidence_trades"],
                 json.dumps(other, sort_keys=True), row["body"], row["generator"], db.utc_now()),
            )
            other_id = cur.lastrowid
    finally:
        conn.close()
    assert client.post(f"/api/proposals/{p['id']}/approve").status_code == 200
    ev = {r["proposal_id"]: r for r in _q("SELECT * FROM proposal_events")}
    assert ev[p["id"]]["status"] == "approved"
    assert ev[other_id]["status"] == "expired" and ev[other_id]["actor"] == "auto"
    assert json.loads(ev[other_id]["detail"]) == {"reason": "version_changed", "version": 2}
    assert client.post(f"/api/proposals/{other_id}/approve").json() == {"detail": "not_open"}


def test_v2_run_matches_validation(client):
    _, p = _validated(client)
    client.post(f"/api/proposals/{p['id']}/approve")
    run = client.post("/api/runs").json()["run"]
    assert run["harness_version"] == 2
    assert {k: run["summary"][k] for k in p["validation"]["proposed"]} == p["validation"]["proposed"]
    nxt = client.get("/api/proposals/latest").json()["proposal"]
    assert nxt["id"] != p["id"] and nxt["change"] == {"key": "stop_loss_pct", "from": 12, "to": 14}
    assert nxt["base_version"] == 2 and nxt["validation"] is None


def test_apply_files_go_through_guardrails():
    files = harness_builder.build_files(US_EXPERT)
    row = {"change": json.dumps({"file": "strategy.yaml", "path": "portfolio.stop_loss_pct", "from": 10, "to": 40}),
           "files": json.dumps(files)}
    with pytest.raises(backtest.StrategyError):
        proposals._applied_files(row)
