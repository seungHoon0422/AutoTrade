"""평가기 (D29). 엔진 출력 숫자만 받는다 — backtest·harness_builder import 금지.

S3c: 승률·최대 낙폭·거래 수를 이 파일에 추가한다 (하네스·엔진은 이 값을 못 바꾼다).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Sequence

EVALUATOR_VERSION = 1


def summary(equity: Sequence[Sequence[Any]], capital_krw: int) -> dict[str, Any]:
    """{"final_krw", "pnl_krw", "pnl_pct", "evaluator_version"}. equity = [(날짜, 원 정수), ...]."""
    final_krw = int(equity[-1][1])  # 엔진이 이미 원 단위 정수로 반올림
    pnl_krw = final_krw - capital_krw
    pnl_pct = (Decimal(pnl_krw) * 100 / Decimal(capital_krw)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return {
        "final_krw": final_krw,
        "pnl_krw": pnl_krw,
        "pnl_pct": float(pnl_pct),
        "evaluator_version": EVALUATOR_VERSION,
    }
