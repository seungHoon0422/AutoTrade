"""S5c 자동 적용 스위치 (docs/steps/S5c.spec.md QA 7, S5c.arch.md 4절, D55~D66)."""
import ast
import json
import re
from pathlib import Path

import pytest

from app import db, harness_builder, proposals, runs, user_settings, versions
from app.guardrails import changes

APP_DIR = Path(__file__).resolve().parents[1] / "app"
KR_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "kr"}  # 3종목·30%·손절 8%
US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%


def _q(sql, args=()):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _count(table, where="1"):
    return _q(f"SELECT COUNT(*) FROM {table} WHERE {where}")[0][0]


def _on(client):
    res = client.put("/api/settings/auto-apply", json={"enabled": True})
    assert res.status_code == 200 and res.json() == {"settings": {"auto_apply": True}}


def _latest(client):
    return client.get("/api/proposals/latest").json()["proposal"]


# --- 설정 API (D55·D62·D63) ---

def test_default_off(client):
    assert client.get("/api/agent/harness").json()["settings"] == {"auto_apply": False}
    client.post("/api/onboarding", json=US_EXPERT)
    body = client.get("/api/agent/harness").json()
    assert body["settings"] == {"auto_apply": False} and "auto_apply" not in body["harness"]
    assert _count("auto_apply_log") == 0


def test_put_toggle_and_same_value(client):
    client.post("/api/onboarding", json=US_EXPERT)
    _on(client)
    assert _count("auto_apply_log") == 1
    _on(client)  # 같은 값 → 행 그대로
    assert _count("auto_apply_log") == 1
    assert client.get("/api/agent/harness").json()["settings"] == {"auto_apply": True}
    res = client.put("/api/settings/auto-apply", json={"enabled": False})
    assert res.json() == {"settings": {"auto_apply": False}}
    assert client.put("/api/settings/auto-apply", json={"enabled": False}).status_code == 200
    assert [r["enabled"] for r in _q("SELECT enabled FROM auto_apply_log ORDER BY id")] == [1, 0]


@pytest.mark.parametrize("body", [
    {"enabled": "true"}, {"enabled": 1}, {"enabled": None}, {}, {"enabled": True, "extra": 1}, {"on": True},
])
def test_put_strict_422(client, body):
    client.post("/api/onboarding", json=US_EXPERT)
    assert client.put("/api/settings/auto-apply", json=body).status_code == 422
    assert _count("auto_apply_log") == 0


def test_put_no_agent_409(client):
    for enabled in (True, False):
        res = client.put("/api/settings/auto-apply", json={"enabled": enabled})
        assert res.status_code == 409 and res.json() == {"detail": "no_agent"}
    assert _count("auto_apply_log") == 0


# --- 꺼짐 = S5b 그대로 ---

def test_off_stays_pending(client):
    client.post("/api/onboarding", json=KR_EXPERT)
    run = client.post("/api/runs").json()["run"]
    assert run["summary"]["final_krw"] == 9_145_329
    p = _latest(client)
    assert p["status"] == "pending" and p["validation"] is None
    assert _count("runs", "kind = 'validation'") == 0 and _count("harness_versions") == 1
    assert _count("proposal_events") == 0


def test_on_before_existing_pending_stays_manual(client):
    """켜기 전에 생긴 기다리는 제안은 그대로 수동. 열린 제안이 있어 새 제안도 없다."""
    client.post("/api/onboarding", json=KR_EXPERT)
    client.post("/api/runs")
    _on(client)
    client.post("/api/runs")
    assert _count("proposals") == 1 and _latest(client)["status"] == "pending"
    assert _count("runs", "kind = 'validation'") == 0


# --- 적용됨 → 다음 실행 보류 (spec QA 3·4) ---

def test_kr_auto_applied_then_held(client):
    client.post("/api/onboarding", json=KR_EXPERT)
    _on(client)
    switch_id = _q("SELECT id FROM auto_apply_log")[0]["id"]
    v1_before = [dict(r) for r in _q("SELECT * FROM harness_versions")]

    run = client.post("/api/runs").json()["run"]
    assert run["summary"] == {"final_krw": 9_145_329, "pnl_krw": -854_671, "pnl_pct": -8.55, "gross_final_krw": 9_160_144,
        "costs_krw": {"commission": 2_575, "tax": 12_240, "total": 14_815}}
    p = _latest(client)
    assert p["status"] == "auto_applied"
    assert p["decided"]["by"] == "auto" and p["decided"]["applied_version"] == 2
    assert p["change"] == {"key": "stop_loss_pct", "from": 8, "to": 10}
    assert p["evidence"][0]["run_id"] == run["id"]
    assert p["validation"]["current"]["final_krw"] == 9_145_329
    assert p["validation"]["proposed"] == {"final_krw": 10_013_749, "pnl_krw": 13_749, "pnl_pct": 0.14}
    agent = client.get("/api/agent").json()["agent"]
    assert agent["version"] == 2 and agent["key_values"]["stop_loss_pct"] == 10

    rows = _q("SELECT * FROM harness_versions ORDER BY version")
    assert [dict(rows[0])] == v1_before  # v1 행 글자 그대로
    v1, v2 = rows
    assert v2["parent_id"] == v1["id"] and v2["source"] == "proposal"
    assert json.loads(v2["meta"]) == {**json.loads(v1["meta"]), "proposal_id": p["id"], "by": "auto"}
    ev = _q("SELECT * FROM proposal_events")
    assert len(ev) == 1 and ev[0]["status"] == "auto_applied" and ev[0]["actor"] == "auto"
    assert ev[0]["applied_version_id"] == v2["id"]
    assert json.loads(ev[0]["detail"]) == {"rule": "final_gte_current", "current_final_krw": 9_145_329,
                                           "proposed_final_krw": 10_013_749, "switch_log_id": switch_id}
    assert _count("runs", "kind = 'validation'") == 1

    # 이어서 실행: v2로 1,003만 원 → 10% → 12% 제안, 검증 973만 원 → 보류
    run2 = client.post("/api/runs").json()["run"]
    assert run2["harness_version"] == 2 and run2["summary"]["final_krw"] == 10_013_749
    p2 = _latest(client)
    assert p2["id"] != p["id"] and p2["status"] == "held" and p2["decided"]["by"] == "auto"
    assert p2["decided"]["applied_version"] is None
    assert p2["change"] == {"key": "stop_loss_pct", "from": 10, "to": 12}
    assert p2["validation"]["proposed"]["final_krw"] == 9_714_289
    assert _count("harness_versions") == 2
    held = _q("SELECT * FROM proposal_events WHERE status = 'held'")
    assert len(held) == 1 and held[0]["actor"] == "auto" and held[0]["applied_version_id"] is None
    assert json.loads(held[0]["detail"]) == {"rule": "final_gte_current", "current_final_krw": 10_013_749,
                                             "proposed_final_krw": 9_714_289, "switch_log_id": switch_id}

    # 보류가 열려 있으면 새 제안 없음 (D61)
    client.post("/api/runs")
    assert _count("proposals") == 2

    # 사용자 승인 → v3 by user
    res = client.post(f"/api/proposals/{p2['id']}/approve")
    assert res.status_code == 200, res.text
    assert res.json()["proposal"]["status"] == "approved" and res.json()["agent"]["key_values"]["stop_loss_pct"] == 12
    v3 = _q("SELECT * FROM harness_versions WHERE version = 3")[0]
    assert json.loads(v3["meta"])["by"] == "user"
    assert _count("auto_apply_log") == 1  # 모든 흐름에서 PUT 때만 바뀐다


def test_us_held(client):
    client.post("/api/onboarding", json=US_EXPERT)
    _on(client)
    client.post("/api/runs")
    p = _latest(client)
    assert p["status"] == "held"
    assert p["validation"]["current"]["final_krw"] == 10_083_427
    assert p["validation"]["proposed"]["final_krw"] == 9_842_297
    assert _count("harness_versions") == 1
    # 보류는 사용자가 거절할 수 있다
    assert client.post(f"/api/proposals/{p['id']}/reject").json()["proposal"]["status"] == "rejected"


def test_held_validate_409(client):
    client.post("/api/onboarding", json=US_EXPERT)
    _on(client)
    client.post("/api/runs")
    p = _latest(client)
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 409 and res.json() == {"detail": "already_validated"}


def test_off_after_on_pending(client):
    client.post("/api/onboarding", json=KR_EXPERT)
    _on(client)
    client.put("/api/settings/auto-apply", json={"enabled": False})
    client.post("/api/runs")
    assert _latest(client)["status"] == "pending" and _count("harness_versions") == 1


# --- 실패와 스위치 두 번 읽기 (D58·D60) ---

def test_validation_failure_stays_pending(client, monkeypatch):
    client.post("/api/onboarding", json=KR_EXPERT)
    _on(client)

    def boom(*a, **k):
        raise runs.ConditionsChanged("engine_version")

    with monkeypatch.context() as m:  # conftest의 환경변수는 그대로 두고 이것만 되돌린다
        m.setattr(runs, "execute_validation", boom)
        res = client.post("/api/runs")
    assert res.status_code == 201
    p = _latest(client)
    assert p["status"] == "pending" and p["validation"] is None
    assert _count("proposal_events") == 0 and _count("harness_versions") == 1
    # 사용자가 S5b 버튼으로 이어 간다
    assert client.post(f"/api/proposals/{p['id']}/validate").status_code == 201
    assert client.post(f"/api/proposals/{p['id']}/approve").status_code == 200


def test_switched_off_during_validation(client, monkeypatch):
    """검증 중에 끄면 적용하지 않고 검증 붙은 pending으로 남는다 (D60)."""
    client.post("/api/onboarding", json=KR_EXPERT)
    _on(client)
    real = runs.execute_validation

    def then_off(conn, user_id, *a, **k):
        rid = real(conn, user_id, *a, **k)
        user_settings.set_auto_apply(conn, user_id, False)  # 사용자가 PUT으로 끈 것과 같은 결과
        return rid

    with monkeypatch.context() as m:
        m.setattr(runs, "execute_validation", then_off)
        client.post("/api/runs")
    p = _latest(client)
    assert p["status"] == "pending" and p["validation"]["proposed"]["final_krw"] == 10_013_749
    assert _count("proposal_events") == 0 and _count("harness_versions") == 1


def test_auto_and_manual_call_same_functions(client, monkeypatch, tmp_path):
    """자동 경로는 수동(실행 → 검증 → 승인)과 같은 함수를 같은 횟수로 부른다 (D57)."""
    def spy(m, counts):
        for mod, name in ((runs, "execute_validation"), (changes, "check_change"), (versions, "append")):
            real = getattr(mod, name)

            def wrapped(*a, _real=real, _name=name, **k):
                counts[_name] = counts.get(_name, 0) + 1
                return _real(*a, **k)

            m.setattr(mod, name, wrapped)

    auto: dict[str, int] = {}
    client.post("/api/onboarding", json=KR_EXPERT)
    _on(client)
    with monkeypatch.context() as m:
        spy(m, auto)
        client.post("/api/runs")
    assert _latest(client)["status"] == "auto_applied"
    assert auto["execute_validation"] == 1 and auto["append"] == 1

    manual: dict[str, int] = {}
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "manual.db"))  # 꺼진 새 DB
    db.init_db()
    client.post("/api/onboarding", json=KR_EXPERT)
    with monkeypatch.context() as m:
        spy(m, manual)
        client.post("/api/runs")
        pid = _latest(client)["id"]
        client.post(f"/api/proposals/{pid}/validate")
        client.post(f"/api/proposals/{pid}/approve")
    assert _latest(client)["status"] == "approved"
    assert manual == auto  # 생성 검사 1 + 검증 1 + 적용 1 = check_change 3


# --- AI가 스위치를 켜는 길이 없음 (D66, arch 4절) ---

def _names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            yield node.id, node
        elif isinstance(node, ast.Attribute):
            yield node.attr, node
        elif isinstance(node, ast.FunctionDef):
            yield node.name, node


def _calls(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if (isinstance(f, ast.Name) and f.id == name) or (isinstance(f, ast.Attribute) and f.attr == name):
                yield node


def _imports(path):
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
            names.update(a.name for a in node.names)
    return names


PY_FILES = sorted(APP_DIR.rglob("*.py"))


def test_set_auto_apply_only_in_put_handler():
    users = sorted({p.name for p in PY_FILES for n, _ in _names(p) if n == "set_auto_apply"})
    assert users == ["routes.py", "user_settings.py"]
    tree = ast.parse((APP_DIR / "routes.py").read_text(encoding="utf-8"))
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        inside = [n for n in ast.walk(fn) if isinstance(n, ast.Attribute) and n.attr == "set_auto_apply"]
        if inside:
            assert fn.name == "put_auto_apply"
            route = [d for d in fn.decorator_list if isinstance(d, ast.Call)][0]
            assert route.func.attr == "put" and route.args[0].value == "/settings/auto-apply"
    total = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "set_auto_apply"]
    assert len(total) == 1


def test_auto_apply_log_writes_only_in_user_settings():
    writers = sorted(p.name for p in PY_FILES if "INSERT INTO auto_apply_log" in p.read_text("utf-8"))
    assert writers == ["user_settings.py"]
    pat = re.compile(r"(UPDATE\s+auto_apply_log|DELETE\s+FROM\s+auto_apply_log)", re.I)
    assert [p.name for p in PY_FILES if pat.search(p.read_text("utf-8"))] == []


def test_user_settings_import_boundary():
    targets = [APP_DIR / f for f in ("proposer.py", "versions.py", "runs.py", "backtest.py", "harness_builder.py")]
    targets += sorted((APP_DIR / "guardrails").glob("*.py"))
    for path in targets:
        assert not [n for n in _imports(path) if "user_settings" in n], path.name


def test_auto_apply_calls_only_in_proposals():
    for name in ("auto_apply", "auto_apply_allows"):
        callers = sorted({p.name for p in PY_FILES if list(_calls(p, name))})
        assert callers == ["proposals.py"], name


@pytest.mark.parametrize("experience", ["beginner", "intermediate", "expert"])
@pytest.mark.parametrize("risk", ["conservative", "balanced", "aggressive"])
@pytest.mark.parametrize("market", ["kr", "us"])
def test_no_switch_in_harness_files(experience, risk, market):
    files = harness_builder.build_files({"experience": experience, "risk": risk, "market": market})
    assert "auto_apply" not in json.dumps(files)
    assert not [k for k in changes.ALLOWED if "auto_apply" in k]
