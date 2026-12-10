"""프로필 → 하네스 v1 파일 생성. 매핑 규칙은 이 파일 한 곳에만 둔다 (D10).

guardrails/는 import·읽기·쓰기 하지 않는다 (D14).
"""
from __future__ import annotations

from pathlib import Path
from string import Template
from typing import Any

import yaml

TEMPLATE_DIR = Path(__file__).resolve().parents[3] / "harness"
TEMPLATE_FILES = ("prompts/system.md", "strategy.yaml", "workflow.yaml", "tools.yaml")

# 매핑 규칙 — docs/steps/S1.md "기획 스펙" 표 2가 기준
BASE_BY_RISK = {  # → strategy.yaml portfolio, 결과 화면 핵심 값 3개
    "conservative": {"max_positions": 5, "position_size_pct": 10, "stop_loss_pct": 3},
    "balanced": {"max_positions": 4, "position_size_pct": 15, "stop_loss_pct": 5},
    "aggressive": {"max_positions": 3, "position_size_pct": 25, "stop_loss_pct": 8},
}
SIZE_ADJ_BY_EXPERIENCE = {"beginner": -5, "intermediate": 0, "expert": 5}  # position_size_pct += (%p)
STOP_ADJ_BY_MARKET = {"kr": 0, "us": 2}  # stop_loss_pct += (%p)
CURRENCY_BY_MARKET = {"kr": "KRW", "us": "USD"}  # → strategy.yaml universe
REPORT_DETAIL_BY_EXPERIENCE = {"beginner": "detailed", "intermediate": "normal", "expert": "brief"}  # → workflow.yaml
# entry 규칙별 숫자 기본값 (D162·D166). 키 = backtest.ENTRY_PARAMS. 온보딩은 아직 A(first_day_equal) — 사는 방식 고르기(L2d)에서 씀
RULE_DEFAULTS: dict[str, dict[str, int]] = {
    "breakout": {
        "lookback_days": 20,  # 돌파선 = 전날까지 20일 종가 최고
        "volume_pct": 200,  # 오늘 거래량 ≥ 20일 평균 × 200%
        "close_above_pct": 3,  # 종가 ≥ 돌파선 × 103%
        "high_near_pct": 25,  # 종가 ≥ 52주 최고 × 75%
        "low_above_pct": 30,  # 종가 ≥ 52주 최저 × 130% (사용자 확인 D166)
        "exit_ma_days": 50,  # 종가 < 50일선이면 판다
    },
}

KEY_VALUE_KEYS = ("max_positions", "position_size_pct", "stop_loss_pct")


def basis(profile: dict[str, str]) -> dict[str, dict[str, Any]]:
    """핵심 값별 근거: {base, adj, by}. by = 보정 출처 프로필 필드 (없으면 None)."""
    base = BASE_BY_RISK[profile["risk"]]
    return {
        "max_positions": {"base": base["max_positions"], "adj": 0, "by": None},
        "position_size_pct": {
            "base": base["position_size_pct"],
            "adj": SIZE_ADJ_BY_EXPERIENCE[profile["experience"]],
            "by": "experience",
        },
        "stop_loss_pct": {
            "base": base["stop_loss_pct"],
            "adj": STOP_ADJ_BY_MARKET[profile["market"]],
            "by": "market",
        },
    }


def _template_vars(profile: dict[str, str]) -> dict[str, Any]:
    values = {key: b["base"] + b["adj"] for key, b in basis(profile).items()}
    return {
        "experience": profile["experience"],
        "risk": profile["risk"],
        "market": profile["market"],
        "currency": CURRENCY_BY_MARKET[profile["market"]],
        "report_detail": REPORT_DETAIL_BY_EXPERIENCE[profile["experience"]],
        **values,
    }


def build_files(profile: dict[str, str]) -> dict[str, str]:
    """템플릿 4종을 렌더해 {상대경로: 텍스트}를 만든다. 누락 키는 KeyError로 터진다."""
    variables = _template_vars(profile)
    return {
        rel: Template((TEMPLATE_DIR / rel).read_text(encoding="utf-8")).substitute(variables)
        for rel in TEMPLATE_FILES
    }


def key_values(files: dict[str, str]) -> dict[str, int]:
    """저장된 strategy.yaml에서 핵심 값 3개를 읽는다 (DB의 파일이 단일 진실)."""
    portfolio = yaml.safe_load(files["strategy.yaml"])["portfolio"]
    return {key: portfolio[key] for key in KEY_VALUE_KEYS}
