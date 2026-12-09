"""S5a 변경 제안: 생성 규칙, 재제안 금지, 거절, 끝 상태, 남의 제안, 저장 거부, DB 제약 (docs/steps/S5a.arch.md 4·7절)."""
import json
import sqlite3

import pytest

from app import backtest, db, prices, proposals, proposer
from app.main import app
from app.guardrails import changes

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%
KR_BEGINNER = {"experience": "beginner", "risk": "conservative", "market": "kr"}  # 손절 3% → 손절 없음


def _count(table):
    conn = db.connect()
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def _start(client, profile=US_EXPERT):
    client.post("/api/onboarding", json=profile)
    return client.post("/api/runs").json()["run"]


# --- 생성 ---

def test_run_creates_spec_proposal(client):
    assert client.get("/api/proposals/latest").json() == {"proposal": None}
    run = _start(client)
    assert run["summary"]["final_krw"] == 10_083_427  # run 응답 그대로 (L1d 가짜 정답)
    p = client.get("/api/proposals/latest").json()["proposal"]
    assert p["status"] == "pending" and p["decided"] is None and p["validation"] is None
    assert p["base_version"] == 1
    assert p["change"] == {"key": "stop_loss_pct", "from": 10, "to": 12}
    assert p["position_krw"] == 3_000_000
    assert p["evidence"] == [{"run_id": run["id"], "t": 3, "date": "2025-01-07"}]  # 체결일
    assert run["trades"][3]["code"] == "NVDA" and run["trades"][3]["action"] == "stop"
    assert p["steps"] == [
        {"kind": "checked", "text": "2025년 모의매매의 손절 1건을 봤어요."},
        {"kind": "found", "text": "10% 내려서 손절한 NVIDIA 주가가 기간 끝엔 산 값보다 20% 높았어요."},
        {"kind": "so", "text": "손절 기준을 10%에서 12%로 넓혀 보면 어떨까요."},
    ]
    assert p["problem"] == p["steps"][1]["text"]
    assert p["expected"] == "잠깐 내렸다가 돌아오는 종목을 덜 팔게 돼요."
    assert p["risk"] == "더 많이 내린 뒤에 팔게 돼서 손실이 커질 수 있어요."
    assert not {"diff", "generator", "detail"} & set(p)  # 원문은 응답에 없음

    conn = db.connect()
    try:
        row = conn.execute("SELECT change, diff, generator FROM proposals").fetchone()
    finally:
        conn.close()
    assert json.loads(row["change"]) == {"file": "strategy.yaml", "path": "portfolio.stop_loss_pct",
                                          "from": 10, "to": 12}
    assert "-  stop_loss_pct: 10\n" in row["diff"] and "+  stop_loss_pct: 12\n" in row["diff"]
    assert row["generator"] == proposer.GENERATOR
    assert _count("harness_versions") == 1  # 제안은 버전을 만들지 않는다


def test_no_proposal_when_condition_fails(client, tmp_path):
    """손절한 NVIDIA가 기간 끝에 산 값 아래(40 < 50)면 제안 없음. 가짜 픽스처 사본만 바꾼다."""
    fixture = json.loads(prices.FIXTURE_PATH.read_text(encoding="utf-8"))
    fixture["closes"]["us"]["NVDA"][-1] = 40
    path = tmp_path / "fake.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    app.dependency_overrides[prices.price_source] = lambda: prices.FakePrices(path)
    try:
        run = _start(client)
    finally:
        app.dependency_overrides.clear()
    assert [t["code"] for t in run["trades"] if t["action"] == "stop"] == ["NVDA"]
    assert client.get("/api/proposals/latest").json() == {"proposal": None}
    assert _count("proposals") == 0


def test_no_proposal_when_prices_differ(client, tmp_path):
    """제안 때 다시 읽은 시세 지문이 run과 다르면 제안 없음 (D51)."""
    fixture = json.loads(prices.FIXTURE_PATH.read_text(encoding="utf-8"))
    fixture["closes"]["us"]["MSFT"][-1] = 183
    path = tmp_path / "fake.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    client.post("/api/onboarding", json=US_EXPERT)
    calls = []

    def source():
        calls.append(1)
        # 실행 = 5개 해 (L1e4)는 원래 시세, 그 뒤(제안 때 다시 읽기)는 바뀐 시세
        return prices.FakePrices() if len(calls) <= 5 else prices.FakePrices(path)

    class Switch:
        name = "fake"

        def bars(self, *args):
            return source().bars(*args)

        def fx(self, *args):
            return prices.FakePrices().fx(*args)

    app.dependency_overrides[prices.price_source] = lambda: Switch()
    try:
        assert client.post("/api/runs").status_code == 201
    finally:
        app.dependency_overrides.clear()
    assert _count("runs") == 5 and _count("proposals") == 0  # 5개 해 (L1e4)


def test_v1_run_makes_no_proposal_without_price_calls(client):
    """엔진 v1 실행 행이면 시세를 읽지 않고 None (D144, arch 11절 #17)."""
    run = _start(client)
    conn = db.connect()
    try:
        with conn:
            conn.execute("DELETE FROM proposals")
            inputs = json.loads(conn.execute("SELECT inputs FROM runs WHERE id = ?", (run["id"],)).fetchone()[0])
            inputs["engine_version"] = 1
            conn.execute("UPDATE runs SET inputs = ? WHERE id = ?", (json.dumps(inputs), run["id"]))

        class Counting:
            name = "fake"
            calls = 0

            def __getattr__(self, attr):
                Counting.calls += 1
                raise AssertionError(attr)

        assert proposals.after_run(conn, 1, run["id"], Counting()) is None
        assert Counting.calls == 0
    finally:
        conn.close()


def test_proposer_none_without_rebound():
    strategy = backtest.Strategy("us", "market_cap_top", "first_day_equal", 3, 30, 10)
    trades = [
        {"date": "2025-01-02", "code": "NVDA", "action": "buy", "price": 50.0, "reason": {}},
        {"date": "2025-01-06", "code": "NVDA", "action": "stop", "price": 45.0,
         "reason": {"entry_price": 50.0, "stop_loss_pct": 10, "threshold": 45.0}},
    ]
    assert proposer.propose(trades, strategy, {"NVDA": 50.0}, {"NVDA": "NVIDIA"}, 2025) is None  # 같으면 없음
    assert proposer.propose(trades, strategy, {"NVDA": 44.0}, {"NVDA": "NVIDIA"}, 2025) is None
    assert proposer.propose(trades[:1], strategy, {"NVDA": 60.0}, {}, 2025) is None  # 손절 없음
    draft = proposer.propose(trades, strategy, {"NVDA": 60.0}, {}, 2025)
    assert draft["evidence_trades"] == [1] and "NVDA 주가가" in draft["problem"]  # 이름 없으면 code
    # 같은 입력 = 같은 출력
    assert draft == proposer.propose(trades, strategy, {"NVDA": 60.0}, {}, 2025)


def test_rise_pct_round_half_up():
    assert proposer._rise_pct(50.0, 60.0) == 20
    assert proposer._rise_pct(200.0, 201.0) == 1  # 0.5 → 1


# --- 재제안 금지, 열린 제안 1건 ---

def test_same_version_no_repropose_after_reject(client):
    _start(client)
    p = client.get("/api/proposals/latest").json()["proposal"]
    assert client.post(f"/api/proposals/{p['id']}/reject").status_code == 200
    client.post("/api/runs")
    assert _count("proposals") == 1
    again = client.get("/api/proposals/latest").json()["proposal"]
    assert again["id"] == p["id"] and again["status"] == "rejected"


def test_open_proposal_blocks_new(client):
    _start(client)
    client.post("/api/runs")
    client.post("/api/runs")
    assert _count("proposals") == 1
    assert client.get("/api/proposals/latest").json()["proposal"]["status"] == "pending"


# --- 거절 ---

def test_reject_keeps_agent(client):
    _start(client)
    agent_before = client.get("/api/agent").json()["agent"]
    p = client.get("/api/proposals/latest").json()["proposal"]
    res = client.post(f"/api/proposals/{p['id']}/reject")
    assert res.status_code == 200
    got = res.json()["proposal"]
    assert got["status"] == "rejected"
    assert got["decided"]["by"] == "user" and got["decided"]["applied_version"] is None
    assert got["decided"]["at"]
    assert client.get("/api/proposals/latest").json()["proposal"] == got  # 새로 불러와도 같음
    assert client.get("/api/agent").json()["agent"] == agent_before
    assert _count("harness_versions") == 1


def test_reject_twice_409(client):
    _start(client)
    pid = client.get("/api/proposals/latest").json()["proposal"]["id"]
    client.post(f"/api/proposals/{pid}/reject")
    res = client.post(f"/api/proposals/{pid}/reject")
    assert res.status_code == 409 and res.json() == {"detail": "not_open"}
    assert _count("proposal_events") == 1


def test_reject_missing_404(client):
    res = client.post("/api/proposals/1/reject")
    assert res.status_code == 404 and res.json() == {"detail": "proposal_not_found"}


def test_other_users_proposal(client):
    _start(client)
    pid = client.get("/api/proposals/latest").json()["proposal"]["id"]
    conn = db.connect()
    try:
        with conn:
            conn.execute("INSERT INTO users (id, created_at) VALUES (2, ?)", (db.utc_now(),))
            conn.execute("UPDATE proposals SET user_id = 2 WHERE id = ?", (pid,))  # 테스트 DB에서만
    finally:
        conn.close()
    assert client.get("/api/proposals/latest").json() == {"proposal": None}
    res = client.post(f"/api/proposals/{pid}/reject")
    assert res.status_code == 404
    assert _count("proposal_events") == 0


# --- 가드레일: 화이트리스트·범위 ---

GOOD = {"file": "strategy.yaml", "path": "portfolio.stop_loss_pct", "from": 10, "to": 12}


@pytest.mark.parametrize("bad", [
    {**GOOD, "path": "universe.market"},          # 화이트리스트 밖
    {**GOOD, "path": "loss_limit"},
    {**GOOD, "file": "workflow.yaml"},
    {**GOOD, "to": 31},                           # 범위 밖
    {**GOOD, "to": 0},
    {**GOOD, "path": "portfolio.max_positions", "from": 3, "to": 11},
    {**GOOD, "path": "portfolio.position_size_pct", "from": 30, "to": 51},
    {**GOOD, "to": 12.5},                         # 정수 아님
    {**GOOD, "to": True},
    {**GOOD, "to": 10},                           # 바뀌는 게 없음
    {**GOOD, "extra": 1},                         # 모양
])
def test_check_change_rejects(bad):
    with pytest.raises(changes.ChangeRejected):
        changes.check_change(bad)


def test_check_change_allows():
    changes.check_change(GOOD)
    changes.check_change({**GOOD, "to": 30})
    assert changes.auto_apply_allows(10_030_000, 10_030_000)
    assert not changes.auto_apply_allows(10_030_000, 9_730_000)


def test_out_of_range_not_saved(client, monkeypatch):
    real = proposer.propose

    def wild(*args, **kwargs):
        draft = real(*args, **kwargs)
        draft["change"] = {**draft["change"], "to": 40}
        return draft

    monkeypatch.setattr(proposer, "propose", wild)
    run = _start(client)
    assert run["summary"]["final_krw"] == 10_083_427
    assert _count("proposals") == 0


def test_outside_whitelist_not_saved(client, monkeypatch):
    real = proposer.propose

    def wild(*args, **kwargs):
        draft = real(*args, **kwargs)
        draft["change"] = {"file": "strategy.yaml", "path": "universe.market", "from": 1, "to": 2}
        return draft

    monkeypatch.setattr(proposer, "propose", wild)
    _start(client)
    assert _count("proposals") == 0


def test_apply_change_one_line_only():
    from app import harness_builder
    files = harness_builder.build_files(US_EXPERT)
    out = proposals.apply_change(files, GOOD)
    assert backtest.parse_strategy(out["strategy.yaml"]).stop_loss_pct == 12
    assert out["strategy.yaml"].replace("stop_loss_pct: 12", "stop_loss_pct: 10") == files["strategy.yaml"]
    with pytest.raises(backtest.StrategyError):
        proposals.apply_change(files, {**GOOD, "from": 9})  # 저장값과 다름
    doubled = {**files, "strategy.yaml": files["strategy.yaml"] + "  stop_loss_pct: 10\n"}
    with pytest.raises(backtest.StrategyError):
        proposals.apply_change(doubled, GOOD)


# --- DB 제약 (D49) ---

def _seed_proposal(client):
    _start(client)
    return client.get("/api/proposals/latest").json()["proposal"]["id"]


def _event(conn, pid, status, actor, applied=None):
    conn.execute(
        "INSERT INTO proposal_events (proposal_id, status, actor, applied_version_id, detail, created_at)"
        " VALUES (?, ?, ?, ?, '{}', ?)",
        (pid, status, actor, applied, db.utc_now()),
    )


def test_db_final_state_only_once(client):
    pid = _seed_proposal(client)
    conn = db.connect()
    try:
        with conn:
            _event(conn, pid, "rejected", "user")
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                _event(conn, pid, "expired", "auto")
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                _event(conn, pid, "approved", "user", 1)
    finally:
        conn.close()


def test_db_actor_and_applied_checks(client):
    pid = _seed_proposal(client)
    conn = db.connect()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                _event(conn, pid, "approved", "auto", 1)  # 자동이 "사람 승인"으로 기록되는 길
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                _event(conn, pid, "approved", "user")  # 적용 버전 없음
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                _event(conn, pid, "rejected", "auto")
    finally:
        conn.close()


def test_db_same_change_once(client):
    _seed_proposal(client)
    conn = db.connect()
    try:
        row = conn.execute("SELECT * FROM proposals").fetchone()
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                conn.execute(
                    "INSERT INTO proposals (user_id, base_version_id, evidence_run_id, evidence_trades,"
                    " change, diff, body, generator, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["user_id"], row["base_version_id"], row["evidence_run_id"], row["evidence_trades"],
                     row["change"], row["diff"], row["body"], row["generator"], db.utc_now()),
                )
    finally:
        conn.close()


def test_runs_latest_ignores_validation(client):
    run = _start(client)
    pid = client.get("/api/proposals/latest").json()["proposal"]["id"]
    conn = db.connect()
    try:
        r = conn.execute("SELECT * FROM runs WHERE id = ?", (run["id"],)).fetchone()
        with conn:
            cur = conn.execute(
                "INSERT INTO runs (user_id, harness_version_id, kind, proposal_id, inputs, trades, equity,"
                " summary, created_at) VALUES (?, ?, 'validation', ?, ?, ?, ?, ?, ?)",
                (r["user_id"], r["harness_version_id"], pid, r["inputs"], r["trades"], r["equity"],
                 r["summary"], db.utc_now()),
            )
        vid = cur.lastrowid
        with pytest.raises(sqlite3.IntegrityError):  # backtest에 proposal_id 금지
            with conn:
                conn.execute(
                    "INSERT INTO runs (user_id, harness_version_id, kind, proposal_id, inputs, trades, equity,"
                    " summary, created_at) VALUES (?, ?, 'backtest', ?, ?, ?, ?, ?, ?)",
                    (r["user_id"], r["harness_version_id"], pid, r["inputs"], r["trades"], r["equity"],
                     r["summary"], db.utc_now()),
                )
    finally:
        conn.close()
    assert client.get("/api/runs/latest").json()["run"]["id"] == run["id"]
    assert client.get(f"/api/runs/{vid}").json() == {"run": None}
