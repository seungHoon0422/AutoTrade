"""엔진 검증 — docs/steps/S3a.arch.md 10절 케이스 1~7. 숫자는 S3a.spec.md 계산 예시 표."""
import pytest

from app import backtest
from app.backtest import Strategy, StrategyError

DATES = ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07", "2025-01-08"]
CODES = ["A", "B", "C"]
STRATEGY = Strategy("us", "market_cap_top", "first_day_equal", 3, 30, 10)
CAPITAL = 10_000_000


def _prices(a, b, c):
    return {code: list(zip(DATES, map(float, closes))) for code, closes in zip(CODES, (a, b, c))}


SPEC = _prices([100, 95, 91, 110, 120], [50, 48, 45, 40, 60], [200, 210, 190, 185, 182])

STRATEGY_YAML = """
profile: {experience: expert, risk: aggressive, market: us}
universe: {market: us, currency: USD, pick: market_cap_top}
entry: first_day_equal
portfolio:
  max_positions: 3
  position_size_pct: 30
  stop_loss_pct: 10
"""


def _final(out):
    return out["equity"][-1][1]


def test_spec_table():
    out = backtest.run(STRATEGY, SPEC, CODES, CAPITAL)
    assert [v for _, v in out["equity"]] == [10_000_000, 9_880_000, 9_280_000, 9_775_000, 10_030_000]
    assert [d for d, _ in out["equity"]] == DATES
    actions = [(t["action"], t["code"], t["date"]) for t in out["trades"]]
    assert actions == [
        ("buy", "A", DATES[0]), ("buy", "B", DATES[0]), ("buy", "C", DATES[0]),
        ("stop", "B", DATES[2]),
        ("end", "A", DATES[4]), ("end", "C", DATES[4]),
    ]
    stop = out["trades"][3]
    assert stop["price"] == 45.0 and stop["amount_krw"] == 2_700_000  # 경계값: 정확히 −10%
    assert stop["reason"] == {"entry_price": 50.0, "stop_loss_pct": 10, "threshold": 45.0}
    assert [t["amount_krw"] for t in out["trades"][4:]] == [3_600_000, 2_730_000]


def test_no_stop():
    prices = _prices([100, 95, 91, 110, 120], [50] * 5, [200, 210, 190, 185, 182])
    assert _final(backtest.run(STRATEGY, prices, CODES, CAPITAL)) == 10_330_000


def test_all_stopped():
    prices = _prices([100, 80, 1, 1, 1], [50, 40, 1, 1, 1], [200, 160, 1, 1, 1])
    out = backtest.run(STRATEGY, prices, CODES, CAPITAL)
    assert _final(out) == 8_200_000
    assert [t["action"] for t in out["trades"]].count("stop") == 3
    assert not [t for t in out["trades"] if t["action"] == "end"]


def test_first_day_buy_amount():
    out = backtest.run(STRATEGY, SPEC, CODES, CAPITAL)
    buys = [t for t in out["trades"] if t["action"] == "buy"]
    assert [t["amount_krw"] for t in buys] == [3_000_000] * 3
    assert [t["shares"] for t in buys] == [30_000.0, 60_000.0, 15_000.0]


def test_deterministic():
    assert backtest.run(STRATEGY, SPEC, CODES, CAPITAL) == backtest.run(STRATEGY, SPEC, CODES, CAPITAL)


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
