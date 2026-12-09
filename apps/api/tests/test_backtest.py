"""엔진 v2 검증 — docs/steps/L1d.arch.md 10절 정답 표, 11절 테스트 1~13. 숫자는 손 계산(arch 10절)."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app import backtest, guardrails
from app.backtest import NoFxRate, NoTradingDays, Strategy, StrategyError

DATES = ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07", "2025-01-08"]
CODES = ["A", "B", "C"]
CAPITAL = 10_000_000
CLOSES = {"A": [100, 95, 91, 110, 120], "B": [50, 48, 45, 40, 60], "C": [200, 210, 190, 185, 182]}
OPENS = {"A": [100, 100, 95, 91, 110], "B": [50, 50, 48, 44, 40], "C": [200, 200, 210, 190, 185]}  # B 01-07 갭
FX = list(zip(DATES, [1400.0, 1410.0, 1390.0, 1420.0, 1430.0]))

# costs.yaml 2025-01 행 사본 (엔진 단위 테스트는 가드레일 파일과 따로 고정. 일치는 test_cost_rows_match_guardrails)
KR_COSTS = {
    "commission_bps": [{"from": "2021-01-01", "buy": 1.5, "sell": 1.5}],
    "sell_tax_bps": [{"from": "2025-01-01", "KOSPI": 15, "KOSDAQ": 15}],
}
US_COSTS = {
    "commission_bps": [{"from": "2021-01-01", "buy": 10, "sell": 10}],
    "sec_fee_per_million_usd": [{"from": "2024-05-22", "rate": 27.80}],
    "taf_per_share_usd": [{"from": "2024-01-01", "rate": 0.000166, "cap": 8.30}],
    "fx_spread_bps": [{"from": "2021-01-01", "value": 5}],
}


def _strategy(market="kr", stop=10, size=30, n=3):
    return Strategy(market, "market_cap_top", "first_day_equal", n, size, stop)


def _bars(opens=OPENS, closes=CLOSES, dates=DATES):
    return {c: [(d, None if o is None else float(o), float(cl)) for d, o, cl in zip(dates, opens[c], closes[c])]
            for c in closes}


def _run(market="kr", stop=10, bars=None, fx=FX, costs=None, size=30, codes=CODES, capital=CAPITAL):
    costs = costs if costs is not None else (KR_COSTS if market == "kr" else US_COSTS)
    return backtest.run(_strategy(market, stop, size, len(codes)), bars or _bars(), codes, capital, costs,
                        None if market == "kr" else fx)


def _rows(out):
    return [(t["date"], t["code"], t["action"], t["price"], t["shares"], t["amount_krw"]) for t in out["trades"]]


def _equity(out):
    return [v for _, v in out["equity"]]


def _cash(out, capital=CAPITAL):
    cash = capital
    for t in out["trades"]:
        cash += {"buy": -t["amount_krw"], "stop": t["amount_krw"]}.get(t["action"], 0)
    return cash


# ---- 1. 정답 표 ----------------------------------------------------------------

def test_kr_stop10_table():
    out = _run("kr", 10)
    assert _equity(out) == [10_000_000, 9_864_010, 9_265_107, 9_699_319, 9_953_857]
    assert [d for d, _ in out["equity"]] == DATES
    assert _rows(out) == [
        ("2025-01-03", "A", "buy", 100.0, 29_995, 2_999_950),
        ("2025-01-03", "B", "buy", 50.0, 59_991, 3_000_000),  # 예산 딱 맞음
        ("2025-01-03", "C", "buy", 200.0, 14_997, 2_999_850),
        ("2025-01-07", "B", "stop", 44.0, 59_991, 2_635_248),  # 판단 01-06 종가 45, 갭 시가 44
        ("2025-01-08", "A", "end", 120.0, 29_995, 3_593_460),
        ("2025-01-08", "C", "end", 182.0, 14_997, 2_724_949),
    ]
    t = out["trades"]
    assert [x["costs_krw"] for x in t[:3]] == [{"commission": 450, "tax": 0, "total": 450}] * 3
    assert t[3]["costs_krw"] == {"commission": 396, "tax": 3_960, "total": 4_356}
    assert t[3]["signal_date"] == "2025-01-06"
    assert t[3]["reason"] == {"entry_price": 50.0, "stop_loss_pct": 10, "threshold": 45.0, "signal_close": 45.0}
    assert t[4]["costs_krw"] == {"commission": 540, "tax": 5_400, "total": 5_940}
    assert t[5]["costs_krw"] == {"commission": 410, "tax": 4_095, "total": 4_505}
    assert [x["virtual"] for x in t] == [False] * 4 + [True] * 2
    assert all(x["fx_rate"] is None for x in t)  # 국내 null (0 아님)
    assert [x["signal_date"] for x in t] == ["2025-01-02"] * 3 + ["2025-01-06", None, None]
    assert t[0]["reason"] == {"entry": "first_day_equal", "position_size_pct": 30, "budget_krw": 3_000_000}
    assert t[0]["gross_krw"] == 2_999_500
    assert _cash(out) == 3_635_448
    assert _cash(out) + t[4]["amount_krw"] + t[5]["amount_krw"] == _equity(out)[-1]


def test_kr_stop8_table():
    out = _run("kr", 8)
    assert _equity(out) == [10_000_000, 9_864_010, 9_265_107, 9_130_354, 9_085_437]
    assert _rows(out) == [
        ("2025-01-03", "A", "buy", 100.0, 29_995, 2_999_950),
        ("2025-01-03", "B", "buy", 50.0, 59_991, 3_000_000),
        ("2025-01-03", "C", "buy", 200.0, 14_997, 2_999_850),
        ("2025-01-07", "A", "stop", 91.0, 29_995, 2_725_040),  # 01-06 종가 91 ≤ 92
        ("2025-01-07", "B", "stop", 44.0, 59_991, 2_635_248),
        ("2025-01-08", "C", "end", 182.0, 14_997, 2_724_949),
    ]
    totals = _totals(out)
    assert totals == {"commission": 2_566, "tax": 12_150, "total": 14_716}


def test_us_stop10_table():
    out = _run("us", 10)
    assert _equity(out) == [10_000_000, 9_849_288, 9_333_087, 9_645_319, 10_025_137]
    assert _rows(out) == [
        ("2025-01-03", "A", "buy", 100.0, 21, 2_944_410),
        ("2025-01-03", "B", "buy", 50.0, 42, 2_944_410),
        ("2025-01-03", "C", "buy", 200.0, 10, 2_804_200),
        ("2025-01-07", "B", "stop", 44.0, 42, 2_564_784),
        ("2025-01-08", "A", "end", 120.0, 21, 3_572_926),
        ("2025-01-08", "C", "end", 182.0, 10, 2_580_447),
    ]
    t = out["trades"]
    assert t[3]["costs_krw"] == {"commission": 2_569, "sec_fee": 72, "taf": 10, "fx": 1_285, "total": 3_936}
    assert t[0]["costs_krw"] == {"commission": 2_940, "sec_fee": 0, "taf": 0, "fx": 1_470, "total": 4_410}
    assert [x["fx_rate"] for x in t] == [1400.0] * 3 + [1390.0, 1420.0, 1420.0]  # 날짜 < 거래일 마지막
    assert _totals(out) == {"commission": 17_413, "sec_fee": 244, "taf": 18, "fx": 8_708, "total": 26_383}


def _totals(out):
    tot = {}
    for t in out["trades"]:
        for k, v in t["costs_krw"].items():
            tot[k] = tot.get(k, 0) + v
    return tot


# ---- 2. 검산 -------------------------------------------------------------------

@pytest.mark.parametrize("market,stop,gross", [("kr", 10, 9_970_008), ("kr", 8, 9_100_153), ("us", 10, 10_051_520)])
def test_checksums(market, stop, gross):
    from app.guardrails import evaluate

    out = _run(market, stop)
    ends = sum(t["amount_krw"] for t in out["trades"] if t["action"] == "end")
    assert _cash(out) + ends == _equity(out)[-1]
    s = evaluate.summary(out["equity"], CAPITAL, out["trades"])
    assert s["evaluator_version"] == 2
    assert s["gross_final_krw"] == gross
    assert s["gross_final_krw"] - s["costs_krw"]["total"] == s["final_krw"] == _equity(out)[-1]
    assert s["costs_krw"] == _totals(out)
    assert sum(v for k, v in s["costs_krw"].items() if k != "total") == s["costs_krw"]["total"]
    for t in out["trades"]:
        c = t["costs_krw"]
        assert sum(v for k, v in c.items() if k != "total") == c["total"]
        assert all(isinstance(v, int) for v in c.values())
        assert isinstance(t["shares"], int) and isinstance(t["amount_krw"], int) and isinstance(t["gross_krw"], int)
        sign = 1 if t["action"] == "buy" else -1
        if t["action"] != "skip":
            assert t["amount_krw"] == t["gross_krw"] + sign * c["total"]
    assert all(isinstance(v, int) for v in _equity(out))


# ---- 3. 마지막 날 판단 → 미체결 --------------------------------------------------

def test_last_day_signal_is_pending_on_end():
    out = _run("kr", 8)
    assert not [t for t in out["trades"] if t["action"] == "stop" and t["code"] == "C"]
    end = [t for t in out["trades"] if t["action"] == "end" and t["code"] == "C"][0]
    assert end["reason"] == {"pending": {"action": "stop", "signal_date": "2025-01-08", "signal_close": 182.0}}
    assert end["virtual"] is True and end["signal_date"] is None


# ---- 4. 시가 None (거래정지) -------------------------------------------------------

def _opens(**changes):
    out = {c: list(v) for c, v in OPENS.items()}
    for code, (i, value) in changes.items():
        out[code][i] = value
    return out


def test_open_none_on_buy_day_fills_next_open():
    out = _run("kr", 10, bars=_bars(_opens(A=(1, None))))
    assert [(t["date"], t["code"], t["action"]) for t in out["trades"][:3]] == [
        ("2025-01-03", "B", "buy"), ("2025-01-03", "C", "buy"), ("2025-01-06", "A", "buy")]
    buy = out["trades"][2]
    assert (buy["price"], buy["signal_date"]) == (95.0, "2025-01-02")
    # 01-03: A 예산은 현금 그대로, B·C만 보유로 평가
    rows = backtest.cost_rows(KR_COSTS, "2025-01-03")
    b, c = out["trades"][0], out["trades"][1]
    value = sum(backtest._deal("kr", "sell", t["shares"], Decimal(close), Decimal(1), rows)["amount_krw"]
                for t, close in ((b, 48), (c, 210)))
    assert out["equity"][1][1] == CAPITAL - b["amount_krw"] - c["amount_krw"] + value


def test_open_none_on_stop_day_fills_next_day():
    out = _run("kr", 10, bars=_bars(_opens(B=(3, None))))
    stop = [t for t in out["trades"] if t["action"] == "stop"][0]
    assert (stop["date"], stop["price"], stop["signal_date"]) == ("2025-01-08", 40.0, "2025-01-06")
    assert stop["reason"]["signal_close"] == 45.0


def test_open_none_until_end():
    out = _run("kr", 10, bars=_bars(_opens() | {"B": [50, 50, 48, None, None]}))
    assert not [t for t in out["trades"] if t["action"] == "stop"]
    end_b = [t for t in out["trades"] if t["action"] == "end" and t["code"] == "B"][0]
    assert end_b["reason"]["pending"] == {"action": "stop", "signal_date": "2025-01-06", "signal_close": 45.0}

    never = _run("kr", 10, bars=_bars(_opens() | {"C": [200, None, None, None, None]}))
    skip = [t for t in never["trades"] if t["code"] == "C"]
    assert len(skip) == 1 and skip[0]["action"] == "skip" and skip[0]["date"] == DATES[-1]
    assert skip[0]["reason"]["why"] == "no_open" and skip[0]["amount_krw"] == 0 and skip[0]["price"] is None
    assert skip[0]["costs_krw"] == {"commission": 0, "tax": 0, "total": 0}
    held = sum(t["amount_krw"] for t in never["trades"] if t["action"] == "end")
    assert _cash(never) + held == _equity(never)[-1]


def test_open_must_be_none_or_positive():
    with pytest.raises(ValueError):
        _run("kr", 10, bars=_bars(_opens(A=(2, 0))))


# ---- 5. 예산 < 1주 ---------------------------------------------------------------

def test_budget_below_one_share_is_skip():
    bars = _bars({c: [x * 10_000 for x in v] for c, v in OPENS.items()},
                 {c: [x * 10_000 for x in v] for c, v in CLOSES.items()})
    out = _run("kr", 10, bars=bars, size=5)  # 예산 50만 원 < 한 주 (100만 원~)
    assert [(t["action"], t["reason"]["why"], t["date"]) for t in out["trades"]] == [
        ("skip", "budget", "2025-01-03")] * 3
    assert all(t["shares"] == 0 and t["amount_krw"] == 0 and t["gross_krw"] == 0 for t in out["trades"])
    assert out["trades"][0]["price"] == 1_000_000.0 and out["trades"][0]["reason"]["budget_krw"] == 500_000
    assert _equity(out) == [CAPITAL] * 5


# ---- 6. 정수 주 최대성 -------------------------------------------------------------

@pytest.mark.parametrize("market,p,r", [
    ("kr", "50", "1"), ("kr", "73100", "1"), ("kr", "999999", "1"), ("kr", "3", "1"),
    ("us", "50", "1400"), ("us", "187.43", "1472.52"), ("us", "0.37", "1390"), ("us", "612.01", "1301.5"),
])
@pytest.mark.parametrize("budget", ["3000000", "500000", "1234567.89"])
def test_whole_shares_is_largest(market, p, r, budget):
    rows = backtest.cost_rows(KR_COSTS if market == "kr" else US_COSTS, "2025-06-02")
    p, r, b = Decimal(p), Decimal(r), Decimal(budget)
    n = backtest._shares(market, b, p, r, rows)
    if n > 0:
        assert backtest._deal(market, "buy", n, p, r, rows)["amount_krw"] <= b
    assert backtest._deal(market, "buy", n + 1, p, r, rows)["amount_krw"] > b


# ---- 7. 비용 행 바뀜 ----------------------------------------------------------------

def test_cost_row_switches_on_fill_day():
    table = guardrails.cost_table("kr", "2022-12-01", "2023-01-31")
    dates = ["2022-12-27", "2022-12-28", "2022-12-29", "2023-01-02", "2023-01-03"]

    def sell_tax(day_index):
        opens = {"A": [100, 100, 100, 100, 100]}
        closes = {"A": [100, 100, 100, 100, 100]}
        closes["A"][day_index - 1] = 50  # 전날 판단 → 그날 시가 매도
        out = backtest.run(_strategy("kr", 10, 30, 1), _bars(opens, closes, dates), ["A"], CAPITAL, table, None)
        stop = [t for t in out["trades"] if t["action"] == "stop"][0]
        return stop["date"], stop["costs_krw"]["tax"], stop["gross_krw"]

    day, tax, gross = sell_tax(2)
    assert day == "2022-12-29" and tax == -(-gross * 23 // 10_000)
    day, tax, gross = sell_tax(3)
    assert day == "2023-01-02" and tax == -(-gross * 20 // 10_000)


# ---- 8. TAF 상한 -------------------------------------------------------------------

def test_taf_cap():
    rows = backtest.cost_rows(US_COSTS, "2025-01-07")
    small = backtest._costs("us", "sell", 100, Decimal(10), Decimal(1400), rows)
    big = backtest._costs("us", "sell", 1_000_000, Decimal(10), Decimal(1400), rows)
    assert small["taf"] == 24  # 100 × 0.000166 × 1400 = 23.24 → 올림 24
    assert big["taf"] == 11_620  # min(166, 8.30) × 1400
    assert backtest._costs("us", "buy", 1_000_000, Decimal(10), Decimal(1400), rows)["taf"] == 0


# ---- 9. 환율 규칙 -------------------------------------------------------------------

def test_fx_same_day_bar_does_not_matter():
    base = _run("us", 10)
    changed_fx = [(d, 9999.0 if d == "2025-01-03" else r) for d, r in FX]  # D1 당일 봉만 바꿈
    out = _run("us", 10, fx=changed_fx)
    assert out["trades"][:3] == base["trades"][:3] and out["equity"][1] == base["equity"][1]


def test_fx_too_old_is_refused():
    assert backtest.fx_on(FX, "2025-01-03") == ("2025-01-02", Decimal("1400.0"))
    assert backtest.fx_on([("2024-12-27", 1.0)], "2025-01-03")[0] == "2024-12-27"  # 7일 = 허용
    with pytest.raises(NoFxRate):
        backtest.fx_on([("2024-12-26", 1.0)], "2025-01-03")  # 8일
    with pytest.raises(NoFxRate):
        backtest.fx_on(FX, "2025-01-02")  # 그날 전 값 없음
    with pytest.raises(NoFxRate):
        _run("us", 10, fx=[("2024-12-20", 1400.0)])


def test_fx_only_for_us():
    with pytest.raises(ValueError):
        backtest.run(_strategy("us"), _bars(), CODES, CAPITAL, US_COSTS, None)
    with pytest.raises(ValueError):
        backtest.run(_strategy("kr"), _bars(), CODES, CAPITAL, KR_COSTS, FX)


# ---- 10·11. 결정성, 달력 ----------------------------------------------------------

def test_deterministic():
    assert _run("us", 10) == _run("us", 10)


def test_calendar_needs_two_days():
    one = {c: v[:1] for c, v in _bars().items()}
    with pytest.raises(NoTradingDays):
        _run("kr", 10, bars=one)
    disjoint = {"A": [("2025-01-02", 1.0, 1.0), ("2025-01-03", 1.0, 1.0)], "B": [("2025-01-06", 1.0, 1.0)]}
    with pytest.raises(NoTradingDays):
        _run("kr", 10, bars=disjoint, codes=["A", "B"])


# ---- 12·13. 가드레일과 같은 규칙 ----------------------------------------------------

def test_cost_rows_match_guardrails():
    for w in guardrails.windows():
        for market in ("kr", "us"):
            table = guardrails.cost_table(market, w["start"], w["end"])
            days = {w["start"], w["end"]}
            for rows in table.values():
                for row in rows:
                    f = date.fromisoformat(row["from"])
                    days |= {(f + timedelta(days=k)).isoformat() for k in (-1, 0, 1)}
            for day in sorted(d for d in days if w["start"] <= d <= w["end"]):
                assert backtest.cost_rows(table, day) == guardrails.cost_rows(market, day), (market, day)


def test_engine_constants_match_guardrails():
    for market in ("kr", "us"):
        c = guardrails.conditions(market, None, engine_version=backtest.ENGINE_VERSION, price_source="fake")
        assert (c["fill"], c["quantity"]) == (backtest.FILL, backtest.QUANTITY)
    assert backtest.ENGINE_VERSION == 2


# ---- 전략 읽기 (v1과 같음) -----------------------------------------------------------

STRATEGY_YAML = """
profile: {experience: expert, risk: aggressive, market: us}
universe: {market: us, currency: USD, pick: market_cap_top}
entry: first_day_equal
portfolio:
  max_positions: 3
  position_size_pct: 30
  stop_loss_pct: 10
"""


STRATEGY = Strategy("us", "market_cap_top", "first_day_equal", 3, 30, 10)


def test_parse_strategy_ok():
    assert backtest.parse_strategy(STRATEGY_YAML) == STRATEGY


@pytest.mark.parametrize("remove", [
    "entry: first_day_equal\n",
    ", pick: market_cap_top",
    "  stop_loss_pct: 10\n",
    "  max_positions: 3\n",
])
def test_parse_strategy_missing_key(remove):
    assert remove in STRATEGY_YAML
    with pytest.raises(StrategyError):
        backtest.parse_strategy(STRATEGY_YAML.replace(remove, ""))


@pytest.mark.parametrize("old,new", [
    ("entry: first_day_equal", "entry: momentum"),
    ("pick: market_cap_top", "pick: random"),
    ("position_size_pct: 30", "position_size_pct: 40"),  # 3 × 40 > 100
    ("stop_loss_pct: 10", "stop_loss_pct: 100"),
])
def test_parse_strategy_bad_value(old, new):
    with pytest.raises(StrategyError):
        backtest.parse_strategy(STRATEGY_YAML.replace(old, new))
