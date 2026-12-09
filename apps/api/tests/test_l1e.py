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


# ---- L1e3 지금 조건과 같은지 (conditions_key 하나 비교, 시세 없이) ------------------------------

def _set_inputs(run_id, change):
    inputs = json.loads(_q("SELECT inputs FROM runs WHERE id = ?", (run_id,))[0][0])
    change(inputs)
    _q("UPDATE runs SET inputs = ? WHERE id = ?", (json.dumps(inputs), run_id))  # 테스트 DB에서만


def test_same_conditions_true_in_all_four_places(client):
    run = _run(client, US_EXPERT)  # 실행 직후 POST
    assert run["same_conditions"] is True
    assert client.get("/api/runs/latest").json()["run"]["same_conditions"] is True
    assert client.get(f"/api/runs/{run['id']}").json()["run"]["same_conditions"] is True
    assert client.get("/api/home").json()["run"]["same_conditions"] is True
    assert "conditions_key" not in run  # 키·지문은 응답에 넣지 않는다


def test_same_conditions_false_when_costs_key_differs(client):
    """비용 표 지문만 다른 v2 행 → 다름 (L1e3 ①). 다른 저장값은 그대로."""
    run = _run(client, KR_EXPERT)

    def other_costs(inputs):
        inputs["costs"]["hash"] = "sha256:" + "1" * 64
        inputs["conditions_key"] = "sha256:" + "0" * 64
    _set_inputs(run["id"], other_costs)
    assert client.get("/api/runs/latest").json()["run"]["same_conditions"] is False
    assert client.get(f"/api/runs/{run['id']}").json()["run"]["same_conditions"] is False
    assert client.get("/api/home").json()["run"]["same_conditions"] is False


def test_same_conditions_false_without_key(client):
    """키 없는 실행(v1) = 다름."""
    from tests.test_runs_v2 import V1_EQUITY, V1_INPUTS, V1_SUMMARY, V1_TRADES

    client.post("/api/onboarding", json=US_EXPERT)
    hv = _q("SELECT id FROM harness_versions")[0][0]
    _q("""INSERT INTO runs (user_id, harness_version_id, kind, inputs, trades, equity, summary, created_at)
          VALUES (1, ?, 'backtest', ?, ?, ?, ?, ?)""",
       (hv, json.dumps(V1_INPUTS), json.dumps(V1_TRADES), json.dumps(V1_EQUITY), json.dumps(V1_SUMMARY),
        db.utc_now()))
    assert "conditions_key" not in V1_INPUTS
    assert client.get("/api/runs/latest").json()["run"]["same_conditions"] is False
    assert client.get("/api/home").json()["run"]["same_conditions"] is False


def test_same_conditions_false_when_engine_changes(client, monkeypatch):
    from app import backtest

    run = _run(client, US_EXPERT)
    monkeypatch.setattr(backtest, "ENGINE_VERSION", backtest.ENGINE_VERSION + 1)
    assert client.get(f"/api/runs/{run['id']}").json()["run"]["same_conditions"] is False


def test_fake_run_differs_from_real_source(client):
    """가짜 실행과 실제 실행은 시세 출처가 달라 서로 다름 (의도, L1e3 가짜 모드)."""
    from app import prices
    from app.main import app

    run = _run(client, US_EXPERT)
    app.dependency_overrides[prices.price_source] = lambda: prices.FdrPrices()
    try:
        assert client.get(f"/api/runs/{run['id']}").json()["run"]["same_conditions"] is False
    finally:
        app.dependency_overrides.clear()


def test_rule_change_keeps_same_conditions(client):
    """규칙만 바뀐 경우(승인): 조건은 그대로 같음 → 화면은 규칙 줄만 (S6a 그대로)."""
    run = _run(client, US_EXPERT)
    p = client.get("/api/proposals/latest").json()["proposal"]
    assert client.post(f"/api/proposals/{p['id']}/validate").status_code == 201
    agent = client.post(f"/api/proposals/{p['id']}/approve").json()["agent"]
    again = client.get("/api/runs/latest").json()["run"]
    assert again["id"] == run["id"] and again["harness_version"] != agent["version"]
    assert again["same_conditions"] is True


# ---- L1e3 ③ 저장해 둔 시세가 기록과 다름 → 503 prices_mismatch -----------------------------------

def _cached_source(cache):
    """임시 캐시 폴더를 쓰는 FdrPrices. 받기 = 가짜 픽스처 값 (실제 값 아님, 외부 호출 0)."""
    from app import prices

    fake = prices.FakePrices()
    return prices.FdrPrices(
        cache,
        fetch_bars=lambda code, start, end: fake.bars("us", [code], start, end)[code],
        fetch_fx=lambda symbol, start, end: fake.fx("fred_dexkous", start, end),
    )


def test_cache_mismatch_run_503_own_detail(client, tmp_path):
    from app import prices
    from app.main import app

    real_before = sorted(p.name for p in prices.DEFAULT_CACHE_DIR.rglob("*.json")) \
        if prices.DEFAULT_CACHE_DIR.exists() else []
    cache = tmp_path / "prices"
    app.dependency_overrides[prices.price_source] = lambda: _cached_source(cache)
    try:
        client.post("/api/onboarding", json=US_EXPERT)
        assert client.post("/api/runs").status_code == 201  # 캐시를 쓴다
        files = sorted((cache / "fdr" / "bars").rglob("*.json"))
        target = files[0]
        data = json.loads(target.read_text(encoding="utf-8"))
        data["bars"][0][2] += 1  # 값 하나만 바꿈 (지문은 그대로)
        target.write_text(json.dumps(data), encoding="utf-8")
        tampered = target.read_text(encoding="utf-8")
        res = client.post("/api/runs")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 503 and res.json() == {"detail": "prices_mismatch"}  # 경로·사유 없음
    assert _q("SELECT COUNT(*) FROM runs")[0][0] == 5  # 첫 실행 5개 해, 새 행 0 (L1e4)
    assert target.read_text(encoding="utf-8") == tampered  # 덮어쓰지 않는다
    after = sorted(p.name for p in prices.DEFAULT_CACHE_DIR.rglob("*.json")) \
        if prices.DEFAULT_CACHE_DIR.exists() else []
    assert after == real_before  # 실제 data/prices 그대로


def test_cache_mismatch_validate_503_own_detail(client):
    from app import prices
    from app.main import app

    class Broken(prices.FakePrices):
        def bars(self, market, codes, start, end):
            raise prices.CacheMismatch("/secret/path/AAPL.json: 지문 불일치")

    client.post("/api/onboarding", json=US_EXPERT)
    client.post("/api/runs")
    p = client.get("/api/proposals/latest").json()["proposal"]
    assert p is not None
    app.dependency_overrides[prices.price_source] = lambda: Broken()
    try:
        res = client.post(f"/api/proposals/{p['id']}/validate")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 503 and res.json() == {"detail": "prices_mismatch"}
    assert "secret" not in res.text
    assert _q("SELECT COUNT(*) FROM runs WHERE kind = 'validation'")[0][0] == 0
