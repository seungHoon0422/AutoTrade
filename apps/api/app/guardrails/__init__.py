"""가드레일 읽기 (D21·D29·D30). guardrails/ 의 파일을 읽기만 한다 — 쓰기·수정 없음.

harness_builder·backtest는 이 패키지를 import하지 않는다 (D14·D29). 평가기는 evaluate.py.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

GUARDRAILS_DIR = Path(__file__).resolve().parents[4] / "guardrails"
DEFAULTS_PATH = GUARDRAILS_DIR / "defaults.yaml"
BACKTEST_PATH = GUARDRAILS_DIR / "backtest.yaml"
UNIVERSE_PATH = GUARDRAILS_DIR / "universe.yaml"
COSTS_PATH = GUARDRAILS_DIR / "costs.yaml"  # 로더는 L1b


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def locked() -> dict[str, Any]:
    """{mode, loss_limit}. loss_limit 키가 없으면 None."""
    data = _load(DEFAULTS_PATH)
    return {"mode": data["mode"], "loss_limit": data.get("loss_limit")}


def windows() -> list[dict[str, str]]:
    """[{"id", "start", "end"}, ...] 연 단위 구간 (D135). 날짜 순, id 중복 없음."""
    data = _load(BACKTEST_PATH)
    rows = [{"id": str(w["id"]), "start": str(w["start"]), "end": str(w["end"])} for w in data["windows"]]
    ids = [w["id"] for w in rows]
    if len(set(ids)) != len(ids) or [w["start"] for w in rows] != sorted(w["start"] for w in rows):
        raise RuntimeError("backtest.yaml windows: id 중복이거나 날짜 순이 아닙니다 (D135)")
    return rows


def backtest() -> dict[str, Any]:
    """{"period": {"start": str, "end": str}, "capital_krw": int}. 백테스트 평가 조건 (D29).

    여러 구간 실행(L1e) 전까지 지금 엔진은 마지막 구간 하나만 쓴다.
    """
    data = _load(BACKTEST_PATH)
    last = windows()[-1]
    return {
        "period": {"start": last["start"], "end": last["end"]},
        "capital_krw": int(data["capital_krw"]),
    }


def universe(market: str, window: str | None = None) -> dict[str, Any]:
    """{"as_of": str, "symbols": [{"code", "name"}, ...]} (파일 순서 = 시가총액 순, D30·D135).

    window 생략 = 마지막 구간. as_of는 그 시장의 구간 첫 거래일이라 구간 start 이상, 7일 이내여야 한다.
    어기거나, code가 문자열이 아니거나, 중복이면 RuntimeError.
    """
    win = {w["id"]: w for w in windows()}
    wid = window if window is not None else list(win)[-1]
    start = win[wid]["start"]
    snap = _load(UNIVERSE_PATH)["snapshots"][wid][market]
    as_of = str(snap["as_of"])
    if not (start <= as_of and date.fromisoformat(as_of) - date.fromisoformat(start) <= timedelta(days=7)):
        raise RuntimeError(f"universe.yaml {wid}/{market} as_of {as_of!r}: 구간 start {start!r} 이후 7일 안이어야 합니다 (D30)")
    symbols = snap["symbols"]
    codes = [s["code"] for s in symbols]
    if not all(isinstance(c, str) for c in codes):
        raise RuntimeError(f"universe.yaml {wid}/{market}: code는 따옴표 문자열이어야 합니다 (D30)")
    if len(set(codes)) != len(codes):
        raise RuntimeError(f"universe.yaml {wid}/{market}: code 중복 (D30)")
    return {"as_of": as_of, "symbols": [{"code": s["code"], "name": str(s["name"])} for s in symbols]}
