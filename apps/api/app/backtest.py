"""백테스트 엔진 (D25). 순수 함수 — LLM·IO·DB·guardrails·prices import 없음.

같은 전략 + 같은 시세 = 같은 결과. 계산은 Decimal. 체결(= 그날 종가)은 run() 안 한 곳에만 (D36).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import yaml

ENGINE_VERSION = 1

ENTRIES = {"first_day_equal"}
PICKS = {"market_cap_top"}
MARKETS = {"kr", "us"}

Bar = tuple[str, float]  # ("YYYY-MM-DD", 종가). prices.Bar와 같은 모양 (import하지 않음)


class StrategyError(Exception):
    """저장된 strategy.yaml 키 없음·허용 밖 값. 기본값으로 채우지 않는다 (D25)."""


class NoTradingDays(Exception):
    """모든 종목에 종가가 있는 날이 없음. 시세 문제라 호출부가 시세 실패로 다룬다."""


@dataclass(frozen=True)
class Strategy:
    market: str
    pick: str
    entry: str
    max_positions: int
    position_size_pct: int | float
    stop_loss_pct: int | float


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


def parse_strategy(strategy_yaml: str) -> Strategy:
    """저장된 strategy.yaml 텍스트 → Strategy. 키 하나라도 없거나 허용 밖이면 StrategyError."""
    try:
        data = yaml.safe_load(strategy_yaml)
    except yaml.YAMLError as e:
        raise StrategyError(f"strategy.yaml 읽기 실패: {e}") from None

    market = _get(data, "universe.market")
    pick = _get(data, "universe.pick")
    entry = _get(data, "entry")
    n = _get(data, "portfolio.max_positions")
    size = _number(_get(data, "portfolio.position_size_pct"), "portfolio.position_size_pct")
    stop = _number(_get(data, "portfolio.stop_loss_pct"), "portfolio.stop_loss_pct")

    if market not in MARKETS:
        raise StrategyError(f"universe.market 허용 밖: {market!r}")
    if pick not in PICKS:
        raise StrategyError(f"universe.pick 허용 밖: {pick!r}")
    if entry not in ENTRIES:
        raise StrategyError(f"entry 허용 밖: {entry!r}")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise StrategyError(f"portfolio.max_positions는 1 이상 정수: {n!r}")
    if not size > 0:
        raise StrategyError(f"portfolio.position_size_pct는 0보다 커야 함: {size!r}")
    if not 0 < stop < 100:
        raise StrategyError(f"portfolio.stop_loss_pct는 0과 100 사이: {stop!r}")
    if Decimal(repr(size)) * n > 100:
        raise StrategyError(f"max_positions × position_size_pct > 100: {n} × {size}")
    return Strategy(market, pick, entry, n, size, stop)


def pick_symbols(strategy: Strategy, candidates: list[dict]) -> list[dict]:
    """market_cap_top: 후보(시가총액 순)에서 앞 max_positions개. 모자라면 StrategyError."""
    if len(candidates) < strategy.max_positions:
        raise StrategyError(f"후보 {len(candidates)}개 < max_positions {strategy.max_positions}")
    return list(candidates[: strategy.max_positions])


def _won(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), ROUND_HALF_UP))


def run(strategy: Strategy, prices: dict[str, list[Bar]], codes: list[str], capital_krw: int) -> dict:
    """{"trades": [Trade], "equity": [["YYYY-MM-DD", int원], ...]}. 규칙은 S3a.arch.md 4절."""
    closes = {c: {d: Decimal(repr(p)) for d, p in prices[c]} for c in codes}
    calendar = sorted(set.intersection(*(set(closes[c]) for c in codes))) if codes else []
    if not calendar:
        raise NoTradingDays("모든 종목에 종가가 있는 날 없음")

    capital = Decimal(capital_krw)
    size_pct = Decimal(repr(strategy.position_size_pct))
    stop_pct = Decimal(repr(strategy.stop_loss_pct))
    trades: list[dict] = []
    equity: list[list] = []

    # D1: 종목마다 capital × P / 100 을 그날 종가에 산다 (소수 수량)
    d1 = calendar[0]
    amount = capital * size_pct / 100
    holdings: dict[str, dict[str, Decimal]] = {}
    cash = capital
    for code in codes:
        price = closes[code][d1]
        shares = amount / price
        holdings[code] = {"shares": shares, "entry": price}
        cash -= amount
        trades.append({
            "date": d1, "code": code, "action": "buy",
            "price": float(price), "shares": float(shares), "amount_krw": _won(amount),
            "reason": {"entry": strategy.entry, "position_size_pct": strategy.position_size_pct},
        })

    for i, day in enumerate(calendar):
        if i > 0:  # 손절: 종가 × 100 ≤ 산 값 × (100 − S). 판 자리는 다시 채우지 않는다
            for code in codes:
                held = holdings.get(code)
                if held is None:
                    continue
                price = closes[code][day]
                if price * 100 <= held["entry"] * (100 - stop_pct):
                    proceeds = held["shares"] * price
                    cash += proceeds
                    del holdings[code]
                    trades.append({
                        "date": day, "code": code, "action": "stop",
                        "price": float(price), "shares": float(held["shares"]),
                        "amount_krw": _won(proceeds),
                        "reason": {
                            "entry_price": float(held["entry"]),
                            "stop_loss_pct": strategy.stop_loss_pct,
                            "threshold": float(held["entry"] * (100 - stop_pct) / 100),
                        },
                    })
        value = cash + sum((h["shares"] * closes[c][day] for c, h in holdings.items()), Decimal(0))
        equity.append([day, _won(value)])

    last = calendar[-1]
    for code in codes:  # 기간 끝 평가 — 매도 아님, 현금 변화 없음
        held = holdings.get(code)
        if held is None:
            continue
        price = closes[code][last]
        trades.append({
            "date": last, "code": code, "action": "end",
            "price": float(price), "shares": float(held["shares"]),
            "amount_krw": _won(held["shares"] * price), "reason": {},
        })

    return {"trades": trades, "equity": equity}
