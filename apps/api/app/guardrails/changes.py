"""바꿀 수 있는 키·범위와 자동 적용 문턱 (D45·D52). AI(생성기)가 못 고치는 쪽.

숫자·dict만 받는다 — backtest·harness_builder·proposer·proposals·runs import 금지 (테스트로 강제).
범위를 guardrails/ 파일로 옮기는 건 사용자 요청 시.
"""
from __future__ import annotations

from typing import Any

FILE = "strategy.yaml"

# strategy.yaml 키 → 허용 범위(정수, 양 끝 포함)
ALLOWED: dict[str, tuple[int, int]] = {
    "portfolio.stop_loss_pct": (1, 30),
    "portfolio.position_size_pct": (1, 50),
    "portfolio.max_positions": (1, 10),  # 종목 후보 10개 (D30)
}

CHANGE_KEYS = {"file", "path", "from", "to"}


class ChangeRejected(Exception):
    """화이트리스트 밖 키·범위 밖 값·모양이 틀린 변경. 저장하지 않는다."""


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def check_change(change: dict[str, Any]) -> None:
    """file == strategy.yaml, path ∈ ALLOWED, from·to 정수(bool 제외), from != to, to 범위 안. 아니면 ChangeRejected."""
    if not isinstance(change, dict) or set(change) != CHANGE_KEYS:
        raise ChangeRejected(f"변경 모양이 틀림: {change!r}")
    if change["file"] != FILE:
        raise ChangeRejected(f"바꿀 수 없는 파일: {change['file']!r}")
    path = change["path"]
    if path not in ALLOWED:
        raise ChangeRejected(f"바꿀 수 없는 키: {path!r}")
    old, new = change["from"], change["to"]
    if not _is_int(old) or not _is_int(new):
        raise ChangeRejected(f"정수가 아님: {old!r} → {new!r}")
    if old == new:
        raise ChangeRejected("바뀌는 값이 없음")
    lo, hi = ALLOWED[path]
    if not lo <= new <= hi:
        raise ChangeRejected(f"{path} 범위 {lo}~{hi} 밖: {new}")


AUTO_APPLY_RULE = "final_gte_current"


def auto_apply_allows(current_final_krw: int, proposed_final_krw: int) -> bool:
    """자동 적용 문턱 (D45, S5c에서 사용): 제안대로 돌린 최종 금액 ≥ 지금."""
    return proposed_final_krw >= current_final_krw
