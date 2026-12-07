"""제안 생성기 (D44·D51). 순수 함수 — L7 Critic이 이 파일을 교체한다.

같은 입력 = 같은 출력. LLM·IO·DB 없음. import는 backtest·표준 라이브러리만
(guardrails·db·runs·prices·proposals·versions·user_settings·sqlite3 금지, 테스트로 강제).
바꿀 수 있는 키·범위 검사는 이 파일이 아니라 guardrails/changes.py (생성기가 자기 검사를 못 건드림).
문구는 docs/steps/S5a.design.md 6절. 생성 시점 텍스트로 저장된다 (D50).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .backtest import Strategy

GENERATOR = "rule_stop_rebound@1"
STOP_WIDEN_PCT = 2  # 손절 기준을 이만큼(%p) 넓힌다

# 바뀌는 키와 방향 → 기대, 위험 (design 6절). 다른 키는 생기면 여기에 더한다
EFFECT = {
    ("portfolio.stop_loss_pct", "widen"): {
        "expected": "잠깐 내렸다가 돌아오는 종목을 덜 팔게 돼요.",
        "risk": "더 많이 내린 뒤에 팔게 돼서 손실이 커질 수 있어요.",
    },
}


def _pct(value: int | float) -> str:
    """10 → "10", 7.5 → "7.5" """
    d = Decimal(repr(value)).normalize()
    return format(d, "f")


def _rise_pct(entry: float, last: float) -> int:
    """(끝 − 산 값) × 100 / 산 값, 정수 반올림 (ROUND_HALF_UP)."""
    e, l = Decimal(repr(entry)), Decimal(repr(last))
    return int(((l - e) * 100 / e).quantize(Decimal("1"), ROUND_HALF_UP))


def propose(
    trades: list[dict[str, Any]],
    strategy: Strategy,
    last_closes: dict[str, float],
    names: dict[str, str],
    year: int,
) -> dict[str, Any] | None:
    """조건이 안 맞으면 None.

    규칙: 순번 순으로 첫 stop 거래 중 last_closes[code] > reason.entry_price 인 것 1건
          → change {"file": "strategy.yaml", "path": "portfolio.stop_loss_pct", "from": S, "to": S + 2}
    반환: {"change", "evidence_trades": [순번], "problem", "expected", "risk",
           "steps": [{"kind": "checked"|"found"|"so", "text"}]}
    year = 근거 실행 기간 시작 연도 ("확인한 것" 문장용).
    """
    stops = [(i, t) for i, t in enumerate(trades) if t.get("action") == "stop"]
    for i, t in stops:
        entry = t.get("reason", {}).get("entry_price")
        last = last_closes.get(t["code"])
        if entry is None or last is None or not last > entry:
            continue
        old = strategy.stop_loss_pct
        new = old + STOP_WIDEN_PCT
        path = "portfolio.stop_loss_pct"
        effect = EFFECT[(path, "widen")]
        name = names.get(t["code"]) or t["code"]
        found = (
            f"{_pct(old)}% 내려서 손절한 {name} 주가가 "
            f"기간 끝엔 산 값보다 {_rise_pct(entry, last)}% 높았어요."
        )
        return {
            "change": {"file": "strategy.yaml", "path": path, "from": old, "to": new},
            "evidence_trades": [i],
            "problem": found,  # 문제 = 찾은 것 (S5a.design "카드와 달리 정한 것" 1·2)
            "expected": effect["expected"],
            "risk": effect["risk"],
            "steps": [
                {"kind": "checked", "text": f"{year}년 모의매매의 손절 {len(stops)}건을 봤어요."},
                {"kind": "found", "text": found},
                {"kind": "so", "text": f"손절 기준을 {_pct(old)}%에서 {_pct(new)}%로 넓혀 보면 어떨까요."},
            ],
        }
    return None
