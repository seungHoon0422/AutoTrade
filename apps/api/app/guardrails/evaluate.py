"""평가기 (D29·D143). 엔진 출력 숫자만 받는다 — backtest·harness_builder import 금지.

S3c: 승률·최대 낙폭·거래 수를 이 파일에 추가한다 (하네스·엔진은 이 값을 못 바꾼다).
v2(L1d): 비용 합계와 비용 전 금액. 같은 매매 기준이라 원 오차 0 (비용 없이 다시 돌린 값 아님).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Sequence

EVALUATOR_VERSION = 2


def summary(equity: Sequence[Sequence[Any]], capital_krw: int, trades: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """{"final_krw", "pnl_krw", "pnl_pct", "evaluator_version", "gross_final_krw", "costs_krw"}.

    equity = [(날짜, 원 정수), ...] (청산 가치, D141). costs_krw = 모든 trades(buy·stop·end·skip)의 항목별 합,
    end 가상 비용 포함. gross_final_krw = final_krw + costs_krw.total.
    trades에 costs_krw가 없으면(v1 모양) KeyError — v1 실행은 다시 평가하지 않는다 (D143).
    """
    final_krw = int(equity[-1][1])  # 엔진이 이미 원 단위 정수
    pnl_krw = final_krw - capital_krw
    pnl_pct = (Decimal(pnl_krw) * 100 / Decimal(capital_krw)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    costs: dict[str, int] = {}
    for t in trades:
        for key, value in t["costs_krw"].items():
            costs[key] = costs.get(key, 0) + int(value)
    return {
        "final_krw": final_krw,
        "pnl_krw": pnl_krw,
        "pnl_pct": float(pnl_pct),
        "evaluator_version": EVALUATOR_VERSION,
        "gross_final_krw": final_krw + costs["total"],
        "costs_krw": costs,
    }
