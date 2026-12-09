"""설정 읽기 한 곳 (D96·D111·D114). 환경변수 먼저, 없으면 apps/api/.env — os.environ에 넣지 않는다.

키 이름은 각 공급자가 선언한다(toss/client.py). 이 파일은 이름을 받아 값만 돌려준다. 값은 로그 0.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values  # requirements에 이미 있음

API_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = API_DIR / ".env"
DATA_DIR = API_DIR / "data"

PROVIDERS = ("toss", "fdr")  # MARKET_DATA_PROVIDER 허용 값 (D111)
DEFAULT_PROVIDER = "toss"


class ConfigError(Exception):
    """앱 시작을 막는 설정 오류(모르는 공급자, 허용 밖 주소). 값은 메시지에 넣지 않는다."""


def value(name: str, env_path: Path | None = None) -> str:
    """환경변수 → .env 순. 없거나 비면 ""."""
    got = os.environ.get(name, "").strip()
    if got:
        return got
    path = ENV_PATH if env_path is None else env_path
    if path.exists():
        return (dotenv_values(path).get(name) or "").strip()
    return ""


def fake_mode() -> bool:
    """AUTOTRADE_PRICES=fake면 표시용 시세 전부 가짜 (D74). 백테스트 시세 스위치와 같은 값."""
    return os.environ.get("AUTOTRADE_PRICES") == "fake"


def fake_session() -> str | None:
    """AUTOTRADE_FAKE_SESSION (D127): 가짜 "장 중" 시계(테스트용). 값은 "open"만, AUTOTRADE_PRICES=fake일 때만.
    그 밖이면 ConfigError로 시작을 막는다. 없으면 None(가짜 기본 시계 = 장 마감). 읽는 곳은 여기 한 곳."""
    raw = os.environ.get("AUTOTRADE_FAKE_SESSION", "").strip()
    if not raw:
        return None
    if raw != "open":
        raise ConfigError("AUTOTRADE_FAKE_SESSION: open")
    if not fake_mode():
        raise ConfigError("AUTOTRADE_FAKE_SESSION needs AUTOTRADE_PRICES=fake")
    return raw


def market_data_provider() -> str:
    name = value("MARKET_DATA_PROVIDER") or DEFAULT_PROVIDER
    if name not in PROVIDERS:
        raise ConfigError("MARKET_DATA_PROVIDER: toss | fdr")
    return name
