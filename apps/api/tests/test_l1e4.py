"""L1e4a 5개 해 실행 (서버) — docs/steps/L1e4.arch.md 8절 가짜 정답, 9절 #1~#8. 가짜 시세만 (외부 호출 0)."""
import json

import pytest

from app import db, guardrails, prices, runs, versions
from app.main import app

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%
KR_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "kr"}  # 3종목·30%·손절 8%
WINDOWS = ["2021", "2022", "2023", "2024", "2025"]

# arch 8절 정답 (가짜 시세, 실제 값 아님): 해마다 (큰 숫자, 손익, 손익률, 비용 합계, 손절 건수)
ANSWERS = {
    "us": [(10_907_569, 907_569, 9.08, 27_841, 0), (9_029_942, -970_058, -9.70, 25_058, 3),
           (9_969_868, -30_132, -0.30, 26_212, 0), (10_062_294, 62_294, 0.62, 26_546, 1),
           (10_083_427, 83_427, 0.83, 26_473, 1)],
    "kr": [(10_874_243, 874_243, 8.74, 25_602, 0), (9_198_649, -801_351, -8.01, 21_487, 3),
           (10_024_198, 24_198, 0.24, 20_795, 0), (9_951_145, -48_855, -0.49, 18_841, 1),
           (9_145_329, -854_671, -8.55, 14_815, 2)],  # 2025 국내 = 손절 1 + 끝 손절 대기 1 (L1e1 그대로)
}
BEGINNER_FINALS = {  # 입문·안정 (5종목·5%), 2021→2025
    "kr": [10_143_091, 9_898_758, 10_001_732, 9_989_747, 9_925_632],
    "us": [10_143_884, 9_895_938, 9_990_584, 9_994_536, 9_919_756],
}


def _q(sql, args=()):
    conn = db.connect()
    try:
        with conn:
            return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _rows():
    return [{"id": r["id"], "inputs": json.loads(r["inputs"])}
            for r in _q("SELECT id, inputs FROM runs WHERE kind = 'backtest' ORDER BY id")]


def _start(client, profile=US_EXPERT):
    client.post("/api/onboarding", json=profile)
    res = client.post("/api/runs")
    assert res.status_code == 201
    return res.json()["run"]


def _with_source(source, fn):
    app.dependency_overrides[prices.price_source] = lambda: source
    try:
        return fn()
    finally:
        app.dependency_overrides.clear()


# ---- #1 5행·같은 batch·구간 순, 응답 = 2025, years = 8절 숫자 ------------------------------

@pytest.mark.parametrize("profile", [US_EXPERT, KR_EXPERT])
def test_five_rows_one_batch_answers(client, profile):
    market = profile["market"]
    run = _start(client, profile)
    rows = _rows()
    assert len(rows) == 5
    assert [r["inputs"]["window"]["id"] for r in rows] == WINDOWS  # 구간 순 INSERT → id 순
    batch = rows[0]["inputs"]["batch"]
    assert isinstance(batch, str) and len(batch) == 32 and all(r["inputs"]["batch"] == batch for r in rows)
    assert run["id"] == rows[-1]["id"] and run["period"]["start"] == "2025-01-02"
    assert [y["window"] for y in run["years"]] == WINDOWS
    assert [y["run_id"] for y in run["years"]] == [r["id"] for r in rows]
    assert set(run["years"][0]) == {"run_id", "window", "final_krw", "pnl_krw", "pnl_pct", "costs_total_krw"}
    got = []
    for y in run["years"]:
        r = client.get(f"/api/runs/{y['run_id']}").json()["run"]
        assert r["summary"]["final_krw"] == y["final_krw"] and r["summary"]["costs_krw"]["total"] == y["costs_total_krw"]
        got.append((y["final_krw"], y["pnl_krw"], y["pnl_pct"], y["costs_total_krw"],
                    sum(t["action"] == "stop" for t in r["trades"])))
    assert got == ANSWERS[market]


@pytest.mark.parametrize("market", ["kr", "us"])
def test_beginner_answers(client, market):
    run = _start(client, {"experience": "beginner", "risk": "conservative", "market": market})
    assert (run["strategy"]["max_positions"], run["strategy"]["position_size_pct"]) == (5, 5)
    assert [y["final_krw"] for y in run["years"]] == BEGINNER_FINALS[market]


def test_years_same_on_every_row_and_latest(client):
    run = _start(client)
    for y in run["years"]:
        assert client.get(f"/api/runs/{y['run_id']}").json()["run"]["years"] == run["years"]
    assert client.get("/api/runs/latest").json()["run"]["years"] == run["years"]


def test_second_run_new_batch(client):
    first = _start(client)
    second = client.post("/api/runs").json()["run"]
    assert len(_rows()) == 10
    assert {y["run_id"] for y in first["years"]}.isdisjoint(y["run_id"] for y in second["years"])
    assert [y["final_krw"] for y in second["years"]] == [y["final_krw"] for y in first["years"]]
    assert len({r["inputs"]["batch"] for r in _rows()}) == 2


# ---- #2 한 해 시세 실패 → 503, 행 0, 제안 0 ----------------------------------------------

class _FailYear(prices.FakePrices):
    def __init__(self, year):
        super().__init__()
        self.year = year

    def bars(self, market, codes, start, end):
        if start.startswith(self.year):
            raise prices.PriceError(f"{self.year} 가짜 실패")
        return super().bars(market, codes, start, end)


@pytest.mark.parametrize("year", ["2021", "2023", "2025"])
def test_one_year_fails_nothing_saved(client, year):
    client.post("/api/onboarding", json=US_EXPERT)
    res = _with_source(_FailYear(year), lambda: client.post("/api/runs"))
    assert res.status_code == 503 and res.json() == {"detail": "prices_unavailable"}
    assert _q("SELECT COUNT(*) FROM runs")[0][0] == 0
    assert _q("SELECT COUNT(*) FROM proposals")[0][0] == 0
    assert client.get("/api/runs/latest").json()["run"] is None


def test_one_year_fails_keeps_previous_batch(client):
    before = _start(client)
    res = _with_source(_FailYear("2023"), lambda: client.post("/api/runs"))
    assert res.status_code == 503
    assert len(_rows()) == 5
    assert client.get("/api/runs/latest").json()["run"]["id"] == before["id"]


def test_us_2023_same_dates_as_kr_is_price_error(client, tmp_path):
    """미국 2023 첫 거래일(01-03) 자리에 국내 날짜(01-02)를 두면 첫 거래일 ≠ as_of → 503, 행 0 (arch 8절)."""
    fixture = json.loads(prices.FIXTURE_PATH.read_text(encoding="utf-8"))
    fixture["years"]["2023"]["us"]["dates"] = fixture["years"]["2023"]["kr"]["dates"]
    path = tmp_path / "fake.json"
    path.write_text(json.dumps(fixture), encoding="utf-8")
    fx = json.loads(prices.FAKE_FX_PATH.read_text(encoding="utf-8"))
    fx["years"]["2023"]["dates"] = fixture["years"]["2023"]["kr"]["dates"]
    fx_path = tmp_path / "fx.json"
    fx_path.write_text(json.dumps(fx), encoding="utf-8")
    client.post("/api/onboarding", json=US_EXPERT)
    res = _with_source(prices.FakePrices(path, fx_path), lambda: client.post("/api/runs"))
    assert res.status_code == 503 and res.json() == {"detail": "prices_unavailable"}
    assert _q("SELECT COUNT(*) FROM runs")[0][0] == 0


def test_insert_failure_rolls_back_all_rows(client, monkeypatch):
    """INSERT 도중 실패해도 0 또는 5 (한 트랜잭션, D151)."""
    client.post("/api/onboarding", json=US_EXPERT)
    real = runs._insert_backtest
    calls = []

    def flaky(*args):
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("가짜 INSERT 실패")
        return real(*args)

    monkeypatch.setattr(runs, "_insert_backtest", flaky)
    conn = db.connect()
    try:
        with pytest.raises(RuntimeError):
            runs.execute(conn, 1, prices.FakePrices())
    finally:
        conn.close()
    assert len(calls) == 3 and _q("SELECT COUNT(*) FROM runs")[0][0] == 0


# ---- #3 최근 결과 = 마지막 구간 행 ------------------------------------------------------

def test_latest_everywhere_is_last_window(client):
    run = _start(client)
    last_id = _rows()[-1]["id"]
    assert guardrails.windows()[-1]["id"] == "2025"
    conn = db.connect()
    try:
        latest = runs.latest(conn, 1)
        assert latest["id"] == last_id and latest["period"]["start"] == guardrails.windows()[-1]["start"]
        hv = conn.execute("SELECT id FROM harness_versions").fetchone()[0]
        assert versions._after(conn, 1, hv)["run_id"] == last_id
    finally:
        conn.close()
    assert run["id"] == last_id
    assert client.get("/api/home").json()["run"]["id"] == last_id
    proposal = _q("SELECT evidence_run_id FROM proposals")
    assert [p[0] for p in proposal] == [last_id]


# ---- #4 행마다 그해 조건 ------------------------------------------------------------------

def test_each_row_has_its_window_conditions(client):
    _start(client)
    for row in _rows():
        inputs, wid = row["inputs"], row["inputs"]["window"]["id"]
        c = guardrails.conditions("us", wid, engine_version=2, price_source="fake")
        assert inputs["window"] == c["window"]
        assert inputs["period"] == {"start": c["window"]["start"], "end": c["window"]["end"]}
        assert inputs["universe_as_of"] == c["universe_as_of"] == guardrails.universe("us", wid)["as_of"]
        assert inputs["conditions_key"] == c["conditions_key"]
        assert inputs["symbols"] == guardrails.universe("us", wid)["symbols"][:3]
    by_year = {r["inputs"]["window"]["id"]: r["inputs"] for r in _rows()}
    assert by_year["2023"]["universe_as_of"] == "2023-01-03"  # 미국 2023 첫 거래일
    assert by_year["2021"]["symbols"] != by_year["2025"]["symbols"]
    assert len({i["conditions_key"] for i in by_year.values()}) == 5
    assert "batch" not in guardrails.KEY_FIELDS


# ---- #5 same_conditions 구간별 -----------------------------------------------------------

def test_same_conditions_true_for_every_row(client):
    _start(client)
    for row in _rows():
        assert client.get(f"/api/runs/{row['id']}").json()["run"]["same_conditions"] is True
        assert runs.same_conditions(row["inputs"], "fake") is True


def test_same_conditions_uses_row_window(client):
    _start(client)
    first = _rows()[0]["inputs"]
    assert first["conditions_key"] != runs.current_key("us", "2025", "fake")  # 2025 키와 비교했으면 다름
    assert first["conditions_key"] == runs.current_key("us", "2021", "fake")
    assert runs.same_conditions({**first, "window": {**first["window"], "id": "2019"}}, "fake") is False  # 없는 구간
    assert runs.same_conditions({k: v for k, v in first.items() if k != "window"}, "fake") is False


# ---- #6 검증 = 근거 구간 1개 --------------------------------------------------------------

class _Recording(prices.FakePrices):
    calls: list = []

    def bars(self, market, codes, start, end):
        _Recording.calls.append(start)
        return super().bars(market, codes, start, end)


def test_validation_one_window_one_row(client):
    _start(client)
    p = client.get("/api/proposals/latest").json()["proposal"]
    _Recording.calls = []
    res = _with_source(_Recording(), lambda: client.post(f"/api/proposals/{p['id']}/validate"))
    assert res.status_code == 201
    assert _Recording.calls == ["2025-01-02"]  # 근거(2025) 구간 하나만 계산
    v = _q("SELECT inputs FROM runs WHERE kind = 'validation'")
    assert len(v) == 1
    vi = json.loads(v[0][0])
    assert vi["window"]["id"] == "2025" and "batch" not in vi
    assert res.json()["proposal"]["validation"]["proposed"]["final_krw"] == 9_842_297  # L1d 정답 그대로


def test_validation_evidence_without_window_409(client):
    _start(client)
    p = client.get("/api/proposals/latest").json()["proposal"]
    row = _q("SELECT id, inputs FROM runs WHERE id = (SELECT evidence_run_id FROM proposals)")[0]
    inputs = json.loads(row["inputs"])
    inputs.pop("window")
    _q("UPDATE runs SET inputs = ? WHERE id = ?", (json.dumps(inputs), row["id"]))
    res = client.post(f"/api/proposals/{p['id']}/validate")
    assert res.status_code == 409 and res.json() == {"detail": "conditions_changed"}
    assert _q("SELECT COUNT(*) FROM runs WHERE kind = 'validation'")[0][0] == 0


# ---- #7 batch 없는 옛 행 → years null -----------------------------------------------------

def test_old_rows_years_null(client):
    from tests.test_runs_v2 import V1_EQUITY, V1_INPUTS, V1_SUMMARY, V1_TRADES

    run = _start(client)
    hv = _q("SELECT id FROM harness_versions")[0][0]
    # L1d~L1e3 v2 행 = 2025 행에서 batch만 뺀 것
    v2 = _q("SELECT inputs, trades, equity, summary FROM runs WHERE id = ?", (run["id"],))[0]
    v2_inputs = json.loads(v2["inputs"])
    v2_inputs.pop("batch")
    ids = []
    for inputs, trades, equity, summary in [(v2_inputs, v2["trades"], v2["equity"], v2["summary"]),
                                            (V1_INPUTS, json.dumps(V1_TRADES), json.dumps(V1_EQUITY),
                                             json.dumps(V1_SUMMARY))]:
        conn = db.connect()
        try:
            with conn:
                ids.append(conn.execute(
                    """INSERT INTO runs (user_id, harness_version_id, kind, inputs, trades, equity, summary, created_at)
                       VALUES (1, ?, 'backtest', ?, ?, ?, ?, ?)""",
                    (hv, json.dumps(inputs), trades, equity, summary, db.utc_now())).lastrowid)
        finally:
            conn.close()
    for run_id in ids:
        res = client.get(f"/api/runs/{run_id}")
        assert res.status_code == 200 and res.json()["run"]["years"] is None
    assert client.get("/api/runs/latest").json()["run"]["years"] is None  # 가장 최근 = v1 행
    assert client.get("/api/home").status_code == 200


# ---- #8 2021 행 by id → 그해 Run, 판단 기록 순번 그대로 ------------------------------------

def test_get_2021_row(client):
    run = _start(client)
    first_id = run["years"][0]["run_id"]
    r = client.get(f"/api/runs/{first_id}").json()["run"]
    assert r["id"] == first_id and r["period"] == {"start": "2021-01-04", "end": "2021-12-31"}
    assert r["evaluated_on"] == "2021-01-08"
    assert [s["code"] for s in r["symbols"]] == ["AAPL", "MSFT", "AMZN"]
    stored = json.loads(_q("SELECT trades FROM runs WHERE id = ?", (first_id,))[0][0])
    assert r["trades"] == stored  # 순번 = 배열 인덱스 (D39)
    assert all(t["date"].startswith("2021") for t in r["trades"])
    assert r["summary"]["final_krw"] == 10_907_569



# ---- L1e4b: 미국 2023 = 구간 시작(01-02, 휴장)이 아니라 실제 첫 거래일·종목 기준일 01-03 ------------------

def test_first_day_and_universe_as_of(client):
    run = _start(client)
    r = client.get(f"/api/runs/{run['years'][2]['run_id']}").json()["run"]
    assert r["period"]["start"] == "2023-01-02"  # 구간 시작 그대로 (저장값)
    assert r["first_day"] == "2023-01-03" and r["universe_as_of"] == "2023-01-03"
    assert run["first_day"] == run["universe_as_of"] == "2025-01-02"
