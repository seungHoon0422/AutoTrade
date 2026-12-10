"""백테스트 엔진 v2 (D25·D137~D142). 순수 함수 — LLM·IO·DB·guardrails·prices import 없음.

같은 전략 + 같은 시세 + 같은 비용 표 + 같은 환율 = 같은 결과. 계산은 Decimal, 금액은 원 정수.
판단 = 그날 종가, 체결 = 다음 거래일 시가 (run() 안 한 곳, D36·D137). 규칙은 docs/steps/L1d.arch.md 1~5절.
v1(그날 종가 체결·소수 주) 재계산은 커밋 b84911d (D144).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Any

import yaml

ENGINE_VERSION = 2
FILL = "next_open"  # runs가 guardrails conditions()의 fill·quantity와 같은지 확인한다 (다르면 RuntimeError)
QUANTITY = "whole_shares"
KR_TAX_COLUMN = "KOSPI"  # universe.yaml rules.kr = KOSPI 보통주. KOSDAQ 후보가 생기면 종목별로
FX_MAX_AGE_DAYS = 7  # 고른 환율 봉이 거래일보다 이보다 오래되면 거부 (D140)

ENTRIES = {"first_day_equal", "breakout"}  # 규칙 종류 목록 (D162). AI·하네스가 못 늘림
RUN_ENTRIES = {"first_day_equal"}  # run()이 실행하는 규칙. breakout은 엔진 v3(L2c)부터
# 규칙별 숫자 묶음 키 (전부 정수, D162). 정의는 app/signals.py, 기본값은 harness_builder.RULE_DEFAULTS
ENTRY_PARAMS = {
    "first_day_equal": (),
    "breakout": ("lookback_days", "volume_pct", "close_above_pct", "high_near_pct", "low_above_pct", "exit_ma_days"),
}
BREAKOUT_MAX_DAYS = 251  # lookback_days·exit_ma_days 상한: 준비 기간 252개 봉(d 포함) 안에서 계산되게 (D158)
PICKS = {"market_cap_top"}
MARKETS = {"kr", "us"}

# prices.DayBar·FxBar와 같은 모양 (import하지 않음)
DayBar = tuple[str, float | None, float]  # ("YYYY-MM-DD", 시가 | None(시초 체결 없음), 종가)
FxBar = tuple[str, float]  # ("YYYY-MM-DD", 원/달러)


class StrategyError(Exception):
    """저장된 strategy.yaml 키 없음·허용 밖 값. 기본값으로 채우지 않는다 (D25)."""


class NoTradingDays(Exception):
    """모든 종목에 종가가 있는 날이 2일 미만. 시세 문제라 호출부가 시세 실패로 다룬다."""


class NoFxRate(Exception):
    """거래일 전 환율 봉이 없거나 7일 넘게 오래됨 (D140). 호출부가 시세 실패로 다룬다."""


@dataclass(frozen=True)
class Strategy:
    market: str
    pick: str
    entry: str
    max_positions: int
    position_size_pct: int | float
    stop_loss_pct: int | float
    entry_params: dict[str, int] | None = None  # breakout만: 숫자 6개 (D162). first_day_equal = None


def _get(data: Any, path: str) -> Any:
    node = data
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            raise StrategyError(f"strategy.yaml에 {path} 없음")
        node = node[key]
    return node


def _number(value: Any, path: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StrategyError(f"{path} 숫자 아님: {value!r}")
    return value


def _entry(value: Any) -> tuple[str, dict[str, int] | None]:
    """entry 두 모양 (D162): 옛 문자열 `first_day_equal` = `{rule: first_day_equal}`,
    `{rule: breakout, breakout: {정수 6개}}`. 빠진 값·정수 아님·모르는 키·A에 breakout 블록 → StrategyError."""
    if isinstance(value, str):
        value = {"rule": value}
    if not isinstance(value, dict) or "rule" not in value:
        raise StrategyError(f"entry 모양이 아님: {value!r}")
    rule = value["rule"]
    if not isinstance(rule, str) or rule not in ENTRIES:
        raise StrategyError(f"entry.rule 허용 밖: {rule!r}")
    keys = ENTRY_PARAMS[rule]
    extra = set(value) - {"rule"} - ({rule} if keys else set())
    if extra:
        raise StrategyError(f"entry {rule}에 맞지 않는 키: {sorted(extra)}")
    if not keys:
        return rule, None
    block = value.get(rule)
    if not isinstance(block, dict):
        raise StrategyError(f"entry.{rule} 블록 없음")
    unknown = set(block) - set(keys)
    if unknown:
        raise StrategyError(f"entry.{rule}에 모르는 키: {sorted(unknown)}")
    params: dict[str, int] = {}
    for key in keys:
        if key not in block:
            raise StrategyError(f"strategy.yaml에 entry.{rule}.{key} 없음")
        v = block[key]
        if isinstance(v, bool) or not isinstance(v, int):
            raise StrategyError(f"entry.{rule}.{key}는 정수: {v!r}")
        params[key] = v
    for key in ("lookback_days", "exit_ma_days"):
        if not 1 <= params[key] <= BREAKOUT_MAX_DAYS:
            raise StrategyError(f"entry.breakout.{key}는 1~{BREAKOUT_MAX_DAYS}: {params[key]!r}")
    for key in ("volume_pct", "close_above_pct", "high_near_pct", "low_above_pct"):
        if params[key] < 0:
            raise StrategyError(f"entry.breakout.{key}는 0 이상: {params[key]!r}")
    if params["high_near_pct"] > 100:
        raise StrategyError(f"entry.breakout.high_near_pct는 100 이하: {params['high_near_pct']!r}")
    return rule, params


def parse_strategy(strategy_yaml: str) -> Strategy:
    """저장된 strategy.yaml 텍스트 → Strategy. 키 하나라도 없거나 허용 밖이면 StrategyError."""
    try:
        data = yaml.safe_load(strategy_yaml)
    except yaml.YAMLError as e:
        raise StrategyError(f"strategy.yaml 읽기 실패: {e}") from None

    market = _get(data, "universe.market")
    pick = _get(data, "universe.pick")
    entry, entry_params = _entry(_get(data, "entry"))
    n = _get(data, "portfolio.max_positions")
    size = _number(_get(data, "portfolio.position_size_pct"), "portfolio.position_size_pct")
    stop = _number(_get(data, "portfolio.stop_loss_pct"), "portfolio.stop_loss_pct")

    if market not in MARKETS:
        raise StrategyError(f"universe.market 허용 밖: {market!r}")
    if pick not in PICKS:
        raise StrategyError(f"universe.pick 허용 밖: {pick!r}")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise StrategyError(f"portfolio.max_positions는 1 이상 정수: {n!r}")
    if not size > 0:
        raise StrategyError(f"portfolio.position_size_pct는 0보다 커야 함: {size!r}")
    if not 0 < stop < 100:
        raise StrategyError(f"portfolio.stop_loss_pct는 0과 100 사이: {stop!r}")
    if Decimal(repr(size)) * n > 100:
        raise StrategyError(f"max_positions × position_size_pct > 100: {n} × {size}")
    return Strategy(market, pick, entry, n, size, stop, entry_params)


def pick_symbols(strategy: Strategy, candidates: list[dict]) -> list[dict]:
    """market_cap_top: 후보(시가총액 순)에서 앞 max_positions개. 모자라면 StrategyError."""
    if len(candidates) < strategy.max_positions:
        raise StrategyError(f"후보 {len(candidates)}개 < max_positions {strategy.max_positions}")
    return list(candidates[: strategy.max_positions])


def _won(value: Decimal) -> int:
    """원 단위 반올림 (ROUND_HALF_UP). 비용 전 금액 gross_krw에만."""
    return int(value.quantize(Decimal("1"), ROUND_HALF_UP))


def _up(value: Decimal) -> int:
    """원 단위 올림. 비용 항목마다 한 번 (비용을 낮춰 잡지 않기, D139)."""
    return int(value.to_integral_value(ROUND_CEILING))


def _dec(value: int | float) -> Decimal:
    return Decimal(repr(value))


def fx_on(fx: list[FxBar], day: str) -> tuple[str, Decimal]:
    """거래일 day의 환율 = 봉 중 날짜 < day 마지막 (D140). 없거나 7일 넘게 오래되면 NoFxRate."""
    picked = None
    for d, rate in fx:
        if d < day and (picked is None or d > picked[0]):
            picked = (d, rate)
    if picked is None:
        raise NoFxRate(f"{day} 전 환율 없음")
    if (date.fromisoformat(day) - date.fromisoformat(picked[0])).days > FX_MAX_AGE_DAYS:
        raise NoFxRate(f"{day} 전 마지막 환율 {picked[0]}이 {FX_MAX_AGE_DAYS}일 넘게 오래됨")
    return picked[0], _dec(picked[1])


def cost_rows(costs: dict[str, list[dict]], day: str) -> dict[str, dict]:
    """비용 표 사본(inputs.costs.table)에서 표마다 from ≤ day 마지막 행. guardrails.cost_rows()와 같은 규칙."""
    out = {}
    for name, rows in costs.items():
        hit = [r for r in rows if r["from"] <= day]
        if not hit:
            raise ValueError(f"비용 표 {name}: {day}에 적용할 행 없음")
        out[name] = hit[-1]
    return out


def _costs(market: str, side: str, n: int, p: Decimal, r: Decimal, rows: dict[str, dict]) -> dict[str, int]:
    """한 거래의 비용 항목 (D139). n 주, p 체결가(시장 통화), r 환율(국내 1). 항목마다 원 단위 올림 한 번."""
    big_n = n * p
    g = big_n * r
    commission = _up(g * _dec(rows["commission_bps"][side]) / 10_000)
    if market == "kr":
        tax = _up(g * _dec(rows["sell_tax_bps"][KR_TAX_COLUMN]) / 10_000) if side == "sell" else 0
        return {"commission": commission, "tax": tax, "total": commission + tax}
    if side == "sell":
        sec = _up(big_n * _dec(rows["sec_fee_per_million_usd"]["rate"]) / 1_000_000 * r)
        taf_row = rows["taf_per_share_usd"]
        taf = _up(min(n * _dec(taf_row["rate"]), _dec(taf_row["cap"])) * r)
    else:
        sec = taf = 0
    fx = _up(g * _dec(rows["fx_spread_bps"]["value"]) / 10_000)
    return {"commission": commission, "sec_fee": sec, "taf": taf, "fx": fx,
            "total": commission + sec + taf + fx}


def _zero_costs(market: str) -> dict[str, int]:
    keys = ("commission", "tax") if market == "kr" else ("commission", "sec_fee", "taf", "fx")
    return {**{k: 0 for k in keys}, "total": 0}


def _deal(market: str, side: str, n: int, p: Decimal, r: Decimal, rows: dict[str, dict]) -> dict[str, Any]:
    """{"gross_krw", "costs_krw", "amount_krw"}. 매수 = gross + 비용, 매도 = gross − 비용 (원 정수)."""
    gross = _won(n * p * r)
    costs = _costs(market, side, n, p, r, rows)
    amount = gross + costs["total"] if side == "buy" else gross - costs["total"]
    return {"gross_krw": gross, "costs_krw": costs, "amount_krw": amount}


def _shares(market: str, budget: Decimal, p: Decimal, r: Decimal, rows: dict[str, dict]) -> int:
    """매수 총액(비용 포함) ≤ 예산인 가장 큰 정수 주 (D138). 올림 비용 때문에 위에서 1씩 내려온다."""
    n = int((budget / (p * r)).to_integral_value(ROUND_FLOOR)) + 1
    while n > 0 and _deal(market, "buy", n, p, r, rows)["amount_krw"] > budget:
        n -= 1
    return n


def run(
    strategy: Strategy,
    bars: dict[str, list[DayBar]],
    codes: list[str],
    capital_krw: int,
    costs: dict[str, list[dict]],
    fx: list[FxBar] | None,
) -> dict:
    """{"trades": [Trade], "equity": [["YYYY-MM-DD", int원], ...]}. 규칙은 L1d.arch.md 1~5절.

    costs = inputs.costs.table 사본(표 이름 → 행). fx = 국내 None, 미국 필수 (원/달러 일별 봉).
    """
    if strategy.entry not in RUN_ENTRIES:
        raise StrategyError(f"entry {strategy.entry!r}는 아직 엔진에서 실행하지 않음 (엔진 v3, L2c)")
    market = strategy.market
    if (market == "us") != (fx is not None):
        raise ValueError("fx는 미국만, 미국은 필수")
    table: dict[str, dict[str, tuple[Decimal | None, Decimal]]] = {}
    for c in codes:
        table[c] = {}
        for d, o, cl in bars[c]:
            if o is not None and not o > 0:
                raise ValueError(f"{c} {d}: 시가는 None 또는 양수여야 함 ({o!r})")
            table[c][d] = (None if o is None else _dec(o), _dec(cl))
    calendar = sorted(set.intersection(*(set(table[c]) for c in codes))) if codes else []
    if len(calendar) < 2:
        raise NoTradingDays("모든 종목에 종가가 있는 날이 2일 미만")

    def rate(day: str) -> Decimal:
        return Decimal(1) if fx is None else fx_on(fx, day)[1]

    capital = Decimal(capital_krw)
    size_pct = _dec(strategy.position_size_pct)
    stop_pct = _dec(strategy.stop_loss_pct)
    budget = capital * size_pct / 100  # 종목 예산 고정 (D138). 현금이 남아도 늘지 않는다
    cash = capital_krw  # 원 정수. 모든 금액이 정수라 원 오차 0
    trades: list[dict] = []
    holdings: dict[str, dict[str, Any]] = {}  # code → {"shares": int, "entry": Decimal}
    buy_waiting: list[str] = []  # 체결을 기다리는 매수 (후보 순)
    stop_waiting: dict[str, dict[str, Any]] = {}  # code → {"signal_date", "signal_close"}

    def buy_reason() -> dict[str, Any]:
        return {"entry": strategy.entry, "position_size_pct": strategy.position_size_pct,
                "budget_krw": int(budget.to_integral_value(ROUND_FLOOR))}

    # D0 = as_of: 판단만. 종목마다 매수 주문 (as_of 순위가 그날 종가 시가총액이라 그날 시가 매수는 미래 정보)
    d0 = calendar[0]
    buy_waiting = list(codes)
    equity: list[list] = [[d0, capital_krw]]

    for day in calendar[1:]:
        r = rate(day)
        rows = cost_rows(costs, day)
        fx_rate = None if fx is None else float(r)

        # ① 시가 체결: 매수 → 손절, 종목은 후보 순. 시가 None이면 주문이 남는다
        for code in list(buy_waiting):
            o = table[code][day][0]
            if o is None:
                continue
            buy_waiting.remove(code)
            n = _shares(market, budget, o, r, rows)
            if n == 0:
                trades.append({
                    "date": day, "code": code, "action": "skip", "price": float(o), "shares": 0,
                    "amount_krw": 0, "gross_krw": 0, "costs_krw": _zero_costs(market), "fx_rate": fx_rate,
                    "virtual": False, "signal_date": d0, "reason": {**buy_reason(), "why": "budget"},
                })
                continue
            deal = _deal(market, "buy", n, o, r, rows)
            cash -= deal["amount_krw"]
            holdings[code] = {"shares": n, "entry": o}
            trades.append({
                "date": day, "code": code, "action": "buy", "price": float(o), "shares": n, **deal,
                "fx_rate": fx_rate, "virtual": False, "signal_date": d0, "reason": buy_reason(),
            })
        for code in codes:
            order = stop_waiting.get(code)
            o = table[code][day][0]
            if order is None or o is None:
                continue
            del stop_waiting[code]
            held = holdings.pop(code)
            deal = _deal(market, "sell", held["shares"], o, r, rows)
            cash += deal["amount_krw"]
            trades.append({
                "date": day, "code": code, "action": "stop", "price": float(o), "shares": held["shares"], **deal,
                "fx_rate": fx_rate, "virtual": False, "signal_date": order["signal_date"],
                "reason": {
                    "entry_price": float(held["entry"]),
                    "stop_loss_pct": strategy.stop_loss_pct,
                    "threshold": float(held["entry"] * (100 - stop_pct) / 100),
                    "signal_close": order["signal_close"],
                },
            })

        # ② 종가 판단: 들고 있고 손절 주문이 없는 종목. 기준 = 체결가, 시장 통화 (환율 무관)
        for code in codes:
            held = holdings.get(code)
            if held is None or code in stop_waiting:
                continue
            close = table[code][day][1]
            if close * 100 <= held["entry"] * (100 - stop_pct):
                stop_waiting[code] = {"signal_date": day, "signal_close": float(close)}

        # ③ 종가 평가 = 청산 가치: 현금 + 보유 종목마다 그날 종가로 판 금액(비용 뺌) (D141)
        value = cash + sum(
            _deal(market, "sell", h["shares"], table[c][day][1], r, rows)["amount_krw"] for c, h in holdings.items()
        )
        equity.append([day, value])

    # 기간 끝: 후보 순으로 못 산 매수는 skip(no_open), 보유분은 end(가상 매도, 현금 변화 없음)
    last = calendar[-1]
    r = rate(last)
    rows = cost_rows(costs, last)
    for code in codes:
        if code in buy_waiting:
            trades.append({
                "date": last, "code": code, "action": "skip", "price": None, "shares": 0,
                "amount_krw": 0, "gross_krw": 0, "costs_krw": _zero_costs(market), "fx_rate": None,
                "virtual": False, "signal_date": d0, "reason": {**buy_reason(), "why": "no_open"},
            })
            continue
        held = holdings.get(code)
        if held is None:
            continue
        close = table[code][last][1]
        order = stop_waiting.get(code)
        trades.append({
            "date": last, "code": code, "action": "end", "price": float(close), "shares": held["shares"],
            **_deal(market, "sell", held["shares"], close, r, rows),
            "fx_rate": None if fx is None else float(r), "virtual": True, "signal_date": None,
            "reason": {} if order is None else {"pending": {"action": "stop", **order}},
        })

    return {"trades": trades, "equity": equity}
