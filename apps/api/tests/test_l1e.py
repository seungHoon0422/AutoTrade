"""L1e1·L1e2 Run 응답 — docs/steps/L1e.spec.md 완료 기준 (비용 줄·비용 전후·계산 조건·excluded 기록, 판단 기록 v2 값).

가짜 시세(AUTOTRADE_PRICES=fake) 정답 = L1d.arch 10절. 옛 행은 직접 INSERT/UPDATE한 테스트 DB 행이다(실제 DB 아님).
"""
import json

from app import db

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}
KR_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "kr"}


def _q(sql, args=()):
    conn = db.connect()
    try:
        with conn:
            return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _run(client, profile):
    client.post("/api/onboarding", json=profile)
    return client.post("/api/runs").json()["run"]


# ---- L1e1 ① 가짜 정답, 항목 합 = 합계, 홈 카드 같은 숫자 ----------------------------------

def test_us_costs_in_run_response(client):
    run = _run(client, US_EXPERT)
    s = run["summary"]
    assert (s["final_krw"], s["costs_krw"]["total"], s["gross_final_krw"]) == (10_083_427, 26_473, 10_109_900)
    items = {k: v for k, v in s["costs_krw"].items() if k != "total"}
    assert set(items) == {"commission", "fx", "sec_fee", "taf"} and sum(items.values()) == 26_473
    assert s["gross_final_krw"] - s["costs_krw"]["total"] == s["final_krw"]
    assert sum(t["costs_krw"]["total"] for t in run["trades"]) == 26_473  # 건별 합 = 합계 (L1e2 ④)
    assert client.get("/api/home").json()["run"]["summary"] == s
    assert client.get("/api/runs/latest").json()["run"] == run


def test_kr_costs_in_run_response(client):
    run = _run(client, KR_EXPERT)
    s = run["summary"]
    assert (s["final_krw"], s["costs_krw"]["total"], s["gross_final_krw"]) == (9_145_329, 14_815, 9_160_144)
    assert s["costs_krw"]["commission"] + s["costs_krw"]["tax"] == 14_815
    assert run["fx"] is None  # 국내는 환율 없음 (②)


# ---- L1e1 ② 시작·끝 환율 = inputs.fx, excluded 기록 --------------------------------------

def test_us_fx_and_excluded_from_inputs(client):
    run = _run(client, US_EXPERT)
    inputs = json.loads(_q("SELECT inputs FROM runs WHERE id = ?", (run["id"],))[0][0])
    fx = inputs["fx"]
    assert run["fx"] == {"source": fx["source"], "series": fx["series"], "first": fx["first"], "last": fx["last"]}
    assert run["fx"]["first"] == ["2025-01-02", 1400.0] and run["fx"]["last"] == ["2025-01-07", 1420.0]
    assert "hash" not in run["fx"]  # 지문은 응답에 넣지 않는다
    assert inputs["costs"]["excluded"] == ["slippage", "capital_gains_tax", "dividends"]
    assert run["costs_excluded"] == inputs["costs"]["excluded"]


def test_l1d_run_without_excluded_hides_only_that(client):
    """L1e1 전 v2 실행: excluded 키가 없다 → 응답 null(화면은 그 줄만 숨김). 행은 고치지 않는다."""
    run = _run(client, US_EXPERT)
    inputs = json.loads(_q("SELECT inputs FROM runs WHERE id = ?", (run["id"],))[0][0])
    del inputs["costs"]["excluded"]  # L1d 모양으로 (테스트 DB)
    _q("UPDATE runs SET inputs = ? WHERE id = ?", (json.dumps(inputs), run["id"]))
    again = client.get(f"/api/runs/{run['id']}").json()["run"]
    assert again["costs_excluded"] is None
    assert again["summary"] == run["summary"] and again["fx"] == run["fx"]


# ---- L1e1 ③ v1 실행엔 비용·조건 칸이 없다 -------------------------------------------------

def test_v1_run_has_no_cost_fields(client):
    from tests.test_runs_v2 import V1_EQUITY, V1_INPUTS, V1_SUMMARY, V1_TRADES

    client.post("/api/onboarding", json=US_EXPERT)
    hv = _q("SELECT id FROM harness_versions")[0][0]
    _q("""INSERT INTO runs (user_id, harness_version_id, kind, inputs, trades, equity, summary, created_at)
          VALUES (1, ?, 'backtest', ?, ?, ?, ?, ?)""",
       (hv, json.dumps(V1_INPUTS), json.dumps(V1_TRADES), json.dumps(V1_EQUITY), json.dumps(V1_SUMMARY),
        db.utc_now()))
    run = client.get("/api/runs/latest").json()["run"]
    assert run["engine_version"] == 1
    assert run["summary"] == {"final_krw": 10_030_000, "pnl_krw": 30_000, "pnl_pct": 0.3}
    assert run["fx"] is None and run["costs_excluded"] is None


# ---- L1e2 못 산 종목·갭 손절·못 판 손절 (가짜 픽스처 행, tests/l1e_fixture.py) -------------------

def _fixture_run(client, market):
    from tests import l1e_fixture

    client.post("/api/onboarding", json={**US_EXPERT, "market": market})
    conn = db.connect()
    try:
        run_id = l1e_fixture.insert(conn, 1, market)
    finally:
        conn.close()
    return client.get(f"/api/runs/{run_id}").json()["run"]


def test_fixture_run_has_every_case_us(client):
    run = _fixture_run(client, "us")
    by = {}
    for t in run["trades"]:
        by.setdefault(t["action"], []).append(t)
    skips = {t["code"]: t for t in by["skip"]}
    codes = [s["code"] for s in run["symbols"]]
    budget, costly, no_open = skips[codes[3]], skips[codes[4]], skips[codes[5]]
    assert budget["reason"]["why"] == costly["reason"]["why"] == "budget"
    assert budget["reason"]["budget_krw"] == 1_500_000 and budget["amount_krw"] == 0
    assert round(budget["price"] * budget["fx_rate"]) > 1_500_000  # 예산 < 1주 값
    assert round(costly["price"] * costly["fx_rate"]) <= 1_500_000  # 1주 값 ≤ 예산, 비용 때문에 못 삼
    assert no_open["reason"]["why"] == "no_open" and no_open["price"] is None and no_open["date"] == "2025-01-08"
    (stop,) = by["stop"]
    assert (stop["reason"]["signal_close"], stop["price"], stop["signal_date"], stop["date"]) == (
        45.0, 44.0, "2025-01-06", "2025-01-07")  # 갭: 판단 종가 ≠ 체결가
    pending = [t for t in by["end"] if t["reason"].get("pending")]
    assert len(pending) == 1 and pending[0]["reason"]["pending"]["signal_close"] == 178.0
    assert run["symbols"][1]["stopped_on"] == "2025-01-07"
    assert all(s["stopped_on"] is None for s in run["symbols"][3:])  # 못 산 종목은 손절 아님
    assert sum(t["costs_krw"]["total"] for t in run["trades"]) == run["summary"]["costs_krw"]["total"]
    assert run["summary"]["gross_final_krw"] - run["summary"]["costs_krw"]["total"] == run["summary"]["final_krw"]


def test_fixture_run_kr_has_no_fx(client):
    run = _fixture_run(client, "kr")
    assert run["fx"] is None and all(t["fx_rate"] is None for t in run["trades"])
    skips = [t for t in run["trades"] if t["action"] == "skip"]
    assert sorted(t["reason"]["why"] for t in skips) == ["budget", "budget", "no_open"]
    assert sum(t["costs_krw"]["total"] for t in run["trades"]) == run["summary"]["costs_krw"]["total"]
