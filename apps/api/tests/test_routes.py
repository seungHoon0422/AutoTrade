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
    assert res.json() == {"harness": None}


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
