"""가드레일 읽기 (D21·D29·D30). guardrails/ 의 파일을 읽기만 한다 — 쓰기·수정 없음.

harness_builder·backtest는 이 패키지를 import하지 않는다 (D14·D29). 평가기는 evaluate.py.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

GUARDRAILS_DIR = Path(__file__).resolve().parents[4] / "guardrails"
DEFAULTS_PATH = GUARDRAILS_DIR / "defaults.yaml"
BACKTEST_PATH = GUARDRAILS_DIR / "backtest.yaml"
UNIVERSE_PATH = GUARDRAILS_DIR / "universe.yaml"


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def locked() -> dict[str, Any]:
    """{mode, loss_limit}. loss_limit 키가 없으면 None."""
    data = _load(DEFAULTS_PATH)
    return {"mode": data["mode"], "loss_limit": data.get("loss_limit")}


def backtest() -> dict[str, Any]:
    """{"period": {"start": str, "end": str}, "capital_krw": int}. 백테스트 평가 조건 (D29)."""
    data = _load(BACKTEST_PATH)
    period = data["period"]
    return {
        "period": {"start": str(period["start"]), "end": str(period["end"])},
        "capital_krw": int(data["capital_krw"]),
    }


def universe(market: str) -> dict[str, Any]:
    """{"as_of": str, "symbols": [{"code", "name"}, ...]} (파일 순서 = 시가총액 순, D30).

    as_of가 기간 첫날과 다르거나, code가 문자열이 아니거나, 중복이면 RuntimeError.
    """
    data = _load(UNIVERSE_PATH)
    as_of = data["as_of"]
    start = backtest()["period"]["start"]
    if as_of != start:
        raise RuntimeError(f"universe.yaml as_of {as_of!r} != backtest.yaml period.start {start!r} (D30)")
    symbols = data[market]["symbols"]
    codes = [s["code"] for s in symbols]
    if not all(isinstance(c, str) for c in codes):
        raise RuntimeError(f"universe.yaml {market}: code는 따옴표 문자열이어야 합니다 (D30)")
    if len(set(codes)) != len(codes):
        raise RuntimeError(f"universe.yaml {market}: code 중복 (D30)")
    return {"as_of": as_of, "symbols": [{"code": s["code"], "name": str(s["name"])} for s in symbols]}
