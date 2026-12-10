"""L2b 지표·신호 (D159, L2.arch.md 2절) + entry 두 모양 (D162, 4절). 봉은 전부 합성 값."""
import ast
import sys
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from app import backtest, harness_builder, signals
from app.backtest import StrategyError, parse_strategy

APP_DIR = Path(__file__).resolve().parents[1] / "app"
DEFAULTS = harness_builder.RULE_DEFAULTS["breakout"]


def test_signals_imports_stdlib_only():
    names = set()
    for node in ast.walk(ast.parse((APP_DIR / "signals.py").read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "signals.py는 앱 모듈을 import하지 않는다"
            names.add((node.module or "").split(".")[0])
    assert names and names <= set(sys.stdlib_module_names) | {"__future__"}, names


# ── 지표 하나씩 ───────────────────────────────────────────────

def test_ma_includes_today():
    assert signals.ma([1, 2, 3, 4], 2) == Decimal("3.5")
    assert signals.ma([1, 2, 3, 4], 4) == Decimal("2.5")
    assert signals.ma([1, 2, 3, 4], 5) is None


def test_breakout_line_excludes_today():
    closes = [50.0, 10.0, 12.0, 11.0, 999.0]
    assert signals.breakout_line(closes, 3) == Decimal("12.0")  # 50은 창 밖, 999(오늘)는 뺌
    assert signals.breakout_line(closes, 4) == Decimal("50.0")
    assert signals.breakout_line(closes, 5) is None  # 봉 < L+1


@pytest.mark.parametrize("today, ok", [(103.0, True), (102.99, False), (102.0, False), (104.0, True)])
def test_breakout_close_boundary(today, ok):
    closes = [90.0] * 19 + [100.0, today]  # 돌파선 = 100, 3% 위 = 103 (같음 = 참)
    assert signals.breakout_close(closes, 20, 3) is ok


def test_breakout_close_decimal_exact():
    # float: 1.133×100 = 113.3 < 1.1×103 = 113.30000000000001 (거짓). Decimal(repr)이면 같음 = 참
    assert signals.breakout_close([1.1, 1.133], 1, 3) is True


@pytest.mark.parametrize("today, ok", [(200, True), (199, False), (201, True)])
def test_volume_boundary(today, ok):
    assert signals.volume_surge([100] * 20 + [today], 20, 200) is ok


def test_volume_window_excludes_today():
    # 오늘을 창에 넣으면 합 2100 → 200×100×20 = 400000 < 2100×200 = 420000 (거짓). 빼면 참
    assert signals.volume_surge([100] * 20 + [200], 20, 200) is True
    # 창은 전날까지 L일만: 그 앞 큰 값·None은 영향 없음
    assert signals.volume_surge([10_000] + [100] * 20 + [200], 20, 200) is True
    assert signals.volume_surge([None] + [100] * 20 + [200], 20, 200) is True


def test_volume_none_is_false():
    assert signals.volume_surge([100] * 19 + [None] + [500], 20, 200) is False
    assert signals.volume_surge([100] * 20 + [None], 20, 200) is False
    assert signals.volume_surge([100] * 20, 20, 200) is False  # 봉 < L+1


def _linear(n=252):
    return [100.0 + i for i in range(n)]  # 100 .. 351, 오늘 = 52주 최고


def test_trend_template_linear_true_flat_false():
    assert signals.trend_template(_linear(), 25, 30) is True
    assert signals.trend_template([100.0] * 252, 25, 0) is False  # 종가 = 이동평균 (엄격한 > )
    assert signals.trend_template(_linear(251), 25, 30) is False  # 봉 < 252


@pytest.mark.parametrize("low_pct, ok", [(251, True), (252, False)])
def test_trend_template_low_boundary(low_pct, ok):
    # 52주 최저 100(오늘 포함 252개 첫 봉), 종가 351: 35100 ≥ 100 × (100 + p) ↔ p ≤ 251
    assert signals.trend_template(_linear(), 25, low_pct) is ok


@pytest.mark.parametrize("high_pct, ok", [(25, True), (24, False)])
def test_trend_template_high_boundary(high_pct, ok):
    closes = _linear()
    closes[10] = 468.0  # 52주 최고 468 (이동평균 창 밖), 종가 351 = 468 × 75%
    assert signals.trend_template(closes, high_pct, 30) is ok


def test_trend_template_high_low_window_is_252():
    closes = [1000.0] + _linear()  # 253개: 1000은 52주 창 밖
    assert signals.trend_template(closes, 0, 30) is True


@pytest.mark.parametrize("bump, ok", [(341.5, False), (341.45, True)])
def test_trend_template_ma200_rising_boundary(bump, ok):
    # ma200(d) − ma200(d−20) ∝ (마지막 20개 합 6830) − (인덱스 32..51 합). 같으면 상승 아님
    closes = _linear()
    for i in range(32, 52):
        closes[i] = bump
    assert signals.trend_template(closes, 25, 30) is ok


@pytest.mark.parametrize("today, ok", [(10.0, False), (9.99, True)])
def test_trend_exit_boundary(today, ok):
    closes = [10.0] * 49 + [today]  # 50일선: 10 × 50 < 490 + x ↔ x < 10
    assert signals.trend_exit(closes, 50) is ok
    assert signals.trend_exit(closes[1:], 50) is False  # 봉 < n


# ── 매수 신호 ─────────────────────────────────────────────────

def _buy_series(today=360.5, volume=200):
    closes = [100.0 + i for i in range(251)] + [today]  # 돌파선 = 350, 350 × 103% = 360.5
    volumes = [100] * 251 + [volume]
    return closes, volumes


def test_buy_check_true_with_evidence():
    closes, volumes = _buy_series()
    ok, ev = signals.buy_check(closes, volumes, DEFAULTS)
    assert ok is True
    assert ev == {
        "close": 360.5, "line": 350.0, "volume": 200, "volume_avg": 100.0,
        "ma150": float(signals.ma(closes, 150)), "ma200": float(signals.ma(closes, 200)),
        "ma200_prev": float(signals.ma(closes[:-20], 200)), "high_52w": 360.5, "low_52w": 100.0,
    }
    assert ev["ma150"] > ev["ma200"] > ev["ma200_prev"]
    assert signals.buy_signal(closes, volumes, DEFAULTS) is True


@pytest.mark.parametrize("today, volume", [(360.49, 200), (360.5, 199)])
def test_buy_check_each_condition(today, volume):
    closes, volumes = _buy_series(today, volume)
    ok, ev = signals.buy_check(closes, volumes, DEFAULTS)
    assert ok is False and ev is not None  # 근거 값은 거짓이어도 계산됨


def test_buy_check_trend_template_required():
    closes, volumes = _buy_series()
    ok, _ = signals.buy_check(closes, volumes, {**DEFAULTS, "low_above_pct": 261})  # 360.5 < 100 × 3.61
    assert ok is False


def test_buy_check_needs_252_bars():
    closes, volumes = _buy_series()
    assert signals.buy_check(closes[1:], volumes[1:], DEFAULTS) == (False, None)
    with pytest.raises(ValueError):
        signals.buy_check(closes, volumes[1:], DEFAULTS)


def test_buy_check_volume_none_in_window():
    closes, volumes = _buy_series()
    volumes[-5] = None
    ok, ev = signals.buy_check(closes, volumes, DEFAULTS)
    assert ok is False and ev["volume_avg"] is None


def test_future_bars_do_not_change_signal_on_d():
    closes, volumes = _buy_series()
    d = len(closes) - 1
    future_a = (closes + [10.0] * 30, volumes + [1] * 30)
    future_b = (closes + [900.0 + i for i in range(30)], volumes + [10_000] * 30)
    on_d = [signals.buy_check(c[:d + 1], v[:d + 1], DEFAULTS) for c, v in (future_a, future_b)]
    assert on_d[0] == on_d[1] == signals.buy_check(closes, volumes, DEFAULTS)
    assert on_d[0][0] is True
    exits = [signals.trend_exit(c[:d + 1], 50) for c, _ in (future_a, future_b)]
    assert exits[0] == exits[1] is False


# ── strategy.yaml entry 두 모양 (D162) ────────────────────────

def _yaml(entry):
    return yaml.safe_dump({
        "universe": {"market": "kr", "currency": "KRW", "pick": "market_cap_top"},
        "entry": entry,
        "portfolio": {"max_positions": 3, "position_size_pct": 25, "stop_loss_pct": 8},
    })


def test_rule_defaults_match_engine_keys():
    assert tuple(DEFAULTS) == backtest.ENTRY_PARAMS["breakout"] == signals.PARAM_KEYS
    assert DEFAULTS == {"lookback_days": 20, "volume_pct": 200, "close_above_pct": 3, "high_near_pct": 25,
                        "low_above_pct": 30, "exit_ma_days": 50}


def test_parse_entry_old_string_and_dict_same():
    old = parse_strategy(_yaml("first_day_equal"))
    new = parse_strategy(_yaml({"rule": "first_day_equal"}))
    assert old == new
    assert old.entry == "first_day_equal" and old.entry_params is None


def test_parse_entry_breakout():
    s = parse_strategy(_yaml({"rule": "breakout", "breakout": dict(DEFAULTS)}))
    assert s.entry == "breakout" and s.entry_params == DEFAULTS
    assert "breakout" in backtest.ENTRIES


def test_template_strategy_still_first_day_equal():
    files = harness_builder.build_files({"experience": "expert", "risk": "aggressive", "market": "kr"})
    s = parse_strategy(files["strategy.yaml"])
    assert s.entry == "first_day_equal" and s.entry_params is None


@pytest.mark.parametrize("entry", [
    {"rule": "breakout"},  # 블록 없음
    {"rule": "breakout", "breakout": {k: v for k, v in DEFAULTS.items() if k != "volume_pct"}},  # 빠진 값
    {"rule": "breakout", "breakout": {**DEFAULTS, "volume_pct": 200.0}},  # 정수 아님
    {"rule": "breakout", "breakout": {**DEFAULTS, "close_above_pct": "3"}},
    {"rule": "breakout", "breakout": {**DEFAULTS, "close_above_pct": True}},
    {"rule": "breakout", "breakout": {**DEFAULTS, "volume_x": 2}},  # 모르는 키
    {"rule": "breakout", "breakout": {**DEFAULTS, "lookback_days": 0}},
    {"rule": "breakout", "breakout": {**DEFAULTS, "exit_ma_days": 252}},  # 준비 기간 밖
    {"rule": "breakout", "breakout": {**DEFAULTS, "low_above_pct": -1}},
    {"rule": "breakout", "breakout": {**DEFAULTS, "high_near_pct": 101}},
    {"rule": "first_day_equal", "breakout": dict(DEFAULTS)},  # A에 breakout 블록
    {"rule": "breakout", "breakout": dict(DEFAULTS), "extra": 1},
    {"rule": "rsi"},
    "breakout",  # 문자열은 블록이 없음
    {"breakout": dict(DEFAULTS)},  # rule 없음
    ["first_day_equal"],
])
def test_parse_entry_errors(entry):
    with pytest.raises(StrategyError):
        parse_strategy(_yaml(entry))


def test_run_rejects_breakout_until_engine_v3():
    s = parse_strategy(_yaml({"rule": "breakout", "breakout": dict(DEFAULTS)}))
    bars = {"A": [("2025-01-02", 100.0, 100.0), ("2025-01-03", 100.0, 101.0)]}
    with pytest.raises(StrategyError, match="L2c"):
        backtest.run(s, bars, ["A"], 10_000_000, {}, None)
    assert backtest.ENGINE_VERSION == 2
