"""L1d 엔진 v2 연결 — docs/steps/L1d.arch.md 11절 #15·#16·#19·#20 (runs inputs, 옛 실행 읽기, 환율 시리즈, 가짜 정답)."""
import json

import pytest

from app import backtest, db, guardrails, prices
from app.main import app

US_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "us"}  # 3종목·30%·손절 10%
KR_EXPERT = {"experience": "expert", "risk": "aggressive", "market": "kr"}  # 3종목·30%·손절 8%


def _q(sql, args=()):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def _inputs(run_id):
    return json.loads(_q("SELECT inputs FROM runs WHERE id = ?", (run_id,))[0][0])


def _with_source(client, source, profile):
    client.post("/api/onboarding", json=profile)
    app.dependency_overrides[prices.price_source] = lambda: source
    try:
        return client.post("/api/runs")
    finally:
        app.dependency_overrides.clear()


# ---- #20 가짜 모드 정답 (arch 10절) -------------------------------------------------

def test_fake_answers_us(client):
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    assert run["summary"] == {"final_krw": 10_083_427, "pnl_krw": 83_427, "pnl_pct": 0.83, "gross_final_krw": 10_109_900,
        "costs_krw": {"commission": 17_472, "fx": 8_737, "sec_fee": 246, "taf": 18, "total": 26_473}}
    equity = json.loads(_q("SELECT equity FROM runs WHERE id = ?", (run["id"],))[0][0])
    assert [v for _, v in equity] == [10_000_000, 9_849_288, 9_333_087, 9_703_609, 10_083_427]
    summary = json.loads(_q("SELECT summary FROM runs WHERE id = ?", (run["id"],))[0][0])
    assert summary["evaluator_version"] == 2 and summary["costs_krw"]["total"] == 26_473
    assert summary["gross_final_krw"] == 10_083_427 + 26_473
    p = client.get("/api/proposals/latest").json()["proposal"]
    assert p["change"] == {"key": "stop_loss_pct", "from": 10, "to": 12}  # 제안은 v1과 같이 나온다
    v = client.post(f"/api/proposals/{p['id']}/validate").json()["proposal"]["validation"]
    assert v["proposed"]["final_krw"] == 9_842_297
    vs = json.loads(_q("SELECT summary FROM runs WHERE kind = 'validation'")[0][0])
    assert vs["costs_krw"]["total"] == 26_103


def test_fake_answers_kr(client):
    client.post("/api/onboarding", json=KR_EXPERT)
    run = client.post("/api/runs").json()["run"]
    assert run["summary"] == {"final_krw": 9_145_329, "pnl_krw": -854_671, "pnl_pct": -8.55, "gross_final_krw": 9_160_144,
        "costs_krw": {"commission": 2_575, "tax": 12_240, "total": 14_815}}
    summary = json.loads(_q("SELECT summary FROM runs WHERE id = ?", (run["id"],))[0][0])
    assert summary["costs_krw"] == {"commission": 2_575, "tax": 12_240, "total": 14_815}
    p = client.get("/api/proposals/latest").json()["proposal"]
    v = client.post(f"/api/proposals/{p['id']}/validate").json()["proposal"]["validation"]
    assert v["proposed"]["final_krw"] == 10_013_749
    vs = json.loads(_q("SELECT summary FROM runs WHERE kind = 'validation'")[0][0])
    assert vs["costs_krw"]["total"] == 16_250


# ---- #15 runs inputs v2 -------------------------------------------------------------

def test_inputs_v2_keys_us(client):
    client.post("/api/onboarding", json=US_EXPERT)
    run = client.post("/api/runs").json()["run"]
    assert run["engine_version"] == 2
    inputs = _inputs(run["id"])
    c = guardrails.conditions("us", None, engine_version=2, price_source="fake")
    assert set(inputs) == {"engine_version", "period", "window", "capital_krw", "market", "universe_as_of",
                           "strategy", "symbols", "fill", "quantity", "prices", "fx", "costs", "conditions_key", "batch"}
    assert inputs["conditions_key"] == c["conditions_key"]
    assert inputs["window"] == c["window"] and inputs["period"] == {"start": c["window"]["start"],
                                                                   "end": c["window"]["end"]}
    assert (inputs["fill"], inputs["quantity"]) == ("next_open", "whole_shares")
    assert inputs["costs"] == {"table": c["costs_table"], "hash": c["costs_hash"],
                               "excluded": ["slippage", "capital_gains_tax", "dividends"]}  # L1e1 새 실행부터
    assert inputs["prices"]["source"] == "fake" and inputs["prices"]["fields"] == ["open", "close"]
    fx = inputs["fx"]
    assert fx["source"] == "fake" and fx["series"] == c["fx_source"] and fx["rule"] == "last_before_day"
    assert fx["first"] == ["2025-01-02", 1400.0] and fx["last"] == ["2025-01-07", 1420.0]
    assert fx["hash"] == prices.fingerprint(prices.FakePrices().fx(c["fx_source"], "2024-12-19", "2025-12-31"))
    trades = run["trades"]
    assert all({"gross_krw", "costs_krw", "fx_rate", "virtual", "signal_date"} <= set(t) for t in trades)


def test_inputs_v2_kr_fx_null(client):
    client.post("/api/onboarding", json=KR_EXPERT)
    run = client.post("/api/runs").json()["run"]
    inputs = _inputs(run["id"])
    assert inputs["fx"] is None
    assert inputs["conditions_key"] == guardrails.conditions("kr", None, engine_version=2,
                                                             price_source="fake")["conditions_key"]
    assert all(t["fx_rate"] is None for t in run["trades"])


class _LateStart(prices.FakePrices):
    """첫 거래일이 종목 기준일(01-02)보다 늦은 시세 — 실제 값 아님."""

    def bars(self, market, codes, start, end):
        return {c: [b for b in rows if b[0] != "2025-01-02"] for c, rows in super().bars(market, codes, start, end).items()}


def test_as_of_must_be_first_trading_day(client):
    res = _with_source(client, _LateStart(), KR_EXPERT)
    assert res.status_code == 503 and res.json() == {"detail": "prices_unavailable"}
    assert _q("SELECT COUNT(*) FROM runs")[0][0] == 0


# ---- #19 환율 시리즈 = 가드레일 값 ----------------------------------------------------

class _Recording(prices.FakePrices):
    series: list = []

    def fx(self, series, start, end):
        _Recording.series.append((series, start, end))
        return super().fx(series, start, end)


def test_fx_series_comes_from_guardrails(client):
    _Recording.series = []
    res = _with_source(client, _Recording(), US_EXPERT)
    assert res.status_code == 201
    want = guardrails.conditions("us", None, engine_version=2, price_source="fake")["fx_source"]
    assert want in prices.FX_SERIES
    # 구간 시작 14일 전부터, 해마다 (L1e4)
    assert _Recording.series == [(want, "2020-12-21", "2021-12-31"), (want, "2021-12-20", "2022-12-31"),
                                 (want, "2022-12-19", "2023-12-31"), (want, "2023-12-19", "2024-12-31"),
                                 (want, "2024-12-19", "2025-12-31")]
    assert _inputs(res.json()["run"]["id"])["fx"]["series"] == want


def test_engine_constants_checked_against_guardrails(client, monkeypatch):
    monkeypatch.setattr(backtest, "FILL", "same_close")
    client.post("/api/onboarding", json=US_EXPERT)
    with pytest.raises(RuntimeError):
        client.post("/api/runs")
    assert _q("SELECT COUNT(*) FROM runs")[0][0] == 0


# ---- #16 옛 실행(v1) 읽기 --------------------------------------------------------------

V1_INPUTS = {
    "engine_version": 1, "period": {"start": "2025-01-02", "end": "2025-12-31"}, "capital_krw": 10_000_000,
    "market": "us", "universe_as_of": "2025-01-02",
    "strategy": {"entry": "first_day_equal", "pick": "market_cap_top", "max_positions": 3,
                 "position_size_pct": 30, "stop_loss_pct": 10},
    "symbols": [{"code": "AAPL", "name": "Apple"}, {"code": "NVDA", "name": "NVIDIA"},
                {"code": "MSFT", "name": "Microsoft"}],
    "prices": {"source": "fake", "hash": "sha256:" + "1" * 64},
}
V1_TRADES = [
    {"date": "2025-01-02", "code": "AAPL", "action": "buy", "price": 100.0, "shares": 30000.0, "amount_krw": 3000000,
     "reason": {"entry": "first_day_equal", "position_size_pct": 30}},
    {"date": "2025-01-02", "code": "NVDA", "action": "buy", "price": 50.0, "shares": 60000.0, "amount_krw": 3000000,
     "reason": {"entry": "first_day_equal", "position_size_pct": 30}},
    {"date": "2025-01-02", "code": "MSFT", "action": "buy", "price": 200.0, "shares": 15000.0, "amount_krw": 3000000,
     "reason": {"entry": "first_day_equal", "position_size_pct": 30}},
    {"date": "2025-01-06", "code": "NVDA", "action": "stop", "price": 45.0, "shares": 60000.0,
     "amount_krw": 2700000, "reason": {"entry_price": 50.0, "stop_loss_pct": 10, "threshold": 45.0}},
    {"date": "2025-01-08", "code": "AAPL", "action": "end", "price": 120.0, "shares": 30000.0,
     "amount_krw": 3600000, "reason": {}},
    {"date": "2025-01-08", "code": "MSFT", "action": "end", "price": 182.0, "shares": 15000.0,
     "amount_krw": 2730000, "reason": {}},
]
V1_EQUITY = [["2025-01-02", 10000000], ["2025-01-03", 9880000], ["2025-01-06", 9280000],
             ["2025-01-07", 9775000], ["2025-01-08", 10030000]]
V1_SUMMARY = {"final_krw": 10030000, "pnl_krw": 30000, "pnl_pct": 0.3, "evaluator_version": 1}


def test_v1_run_still_reads(client):
    client.post("/api/onboarding", json=US_EXPERT)
    conn = db.connect()
    try:
        with conn:
            hv = conn.execute("SELECT id FROM harness_versions").fetchone()[0]
            cur = conn.execute(
                """INSERT INTO runs (user_id, harness_version_id, kind, inputs, trades, equity, summary, created_at)
                   VALUES (1, ?, 'backtest', ?, ?, ?, ?, ?)""",
                (hv, json.dumps(V1_INPUTS), json.dumps(V1_TRADES), json.dumps(V1_EQUITY), json.dumps(V1_SUMMARY),
                 db.utc_now()))
            run_id = cur.lastrowid
    finally:
        conn.close()
    res = client.get(f"/api/runs/{run_id}")
    assert res.status_code == 200
    run = res.json()["run"]
    assert run["engine_version"] == 1 and run["trades"] == V1_TRADES
    assert run["summary"] == {"final_krw": 10_030_000, "pnl_krw": 30_000, "pnl_pct": 0.3}
    assert run["symbols"][1] == {"code": "NVDA", "name": "NVIDIA", "stopped_on": "2025-01-06"}
    assert client.get("/api/runs/latest").json()["run"] == run
    home = client.get("/api/home")
    assert home.status_code == 200 and home.json()["run"] == run and home.json()["equity"] == V1_EQUITY
    stored = _q("SELECT inputs, trades, summary FROM runs WHERE id = ?", (run_id,))[0]
    assert json.loads(stored["inputs"]) == V1_INPUTS and json.loads(stored["summary"]) == V1_SUMMARY  # 손대지 않음
