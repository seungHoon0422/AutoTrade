"""잠긴 설정 읽기 (D21). guardrails/defaults.yaml을 읽기만 한다 — 쓰기·수정 없음.

harness_builder는 이 모듈을 import하지 않는다 (D14). 화면 표시용 값만 내려준다.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

DEFAULTS_PATH = Path(__file__).resolve().parents[3] / "guardrails" / "defaults.yaml"


def locked() -> dict[str, Any]:
    """{mode, loss_limit}. loss_limit 키가 없으면 None."""
    data = yaml.safe_load(DEFAULTS_PATH.read_text(encoding="utf-8")) or {}
    return {"mode": data["mode"], "loss_limit": data.get("loss_limit")}
