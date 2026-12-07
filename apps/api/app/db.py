"""SQLite 연결·스키마 (D9). 표준 라이브러리 sqlite3만 쓴다."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "autotrade.db"

LOCAL_USER_ID = 1  # D12: 로컬 사용자 1명

SCHEMA_VERSION = 2  # D18·D33: 기존 테이블의 컬럼·제약이 바뀔 때 +1 (테이블 추가만이면 유지), SCHEMA 끝의 PRAGMA 값과 같게

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id          INTEGER PRIMARY KEY,
  created_at  TEXT NOT NULL,
  experience  TEXT CHECK (experience IN ('beginner','intermediate','expert')),
  risk        TEXT CHECK (risk IN ('conservative','balanced','aggressive')),
  market      TEXT CHECK (market IN ('kr','us'))
);

CREATE TABLE IF NOT EXISTS harness_versions (
  id          INTEGER PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES users(id),
  version     INTEGER NOT NULL,
  parent_id   INTEGER REFERENCES harness_versions(id),
  source      TEXT NOT NULL CHECK (source IN ('onboarding')),
  files       TEXT NOT NULL,                 -- JSON {경로: 텍스트}. AI 수정 영역, S5 diff 대상
  meta        TEXT NOT NULL,                 -- JSON {"profile":{...},"basis":{...}}. 서버만 INSERT 때 씀 (D16)
  created_at  TEXT NOT NULL,
  UNIQUE (user_id, version)
);

-- 실행 기록 (D28). 추가만 — UPDATE·DELETE 없음. 테이블 추가만이라 SCHEMA_VERSION 유지 (D33)
CREATE TABLE IF NOT EXISTS runs (
  id                  INTEGER PRIMARY KEY,
  user_id             INTEGER NOT NULL REFERENCES users(id),
  harness_version_id  INTEGER NOT NULL REFERENCES harness_versions(id),
  kind                TEXT NOT NULL CHECK (kind IN ('backtest')),
  inputs              TEXT NOT NULL,   -- JSON. 재현에 필요한 입력 전부
  trades              TEXT NOT NULL,   -- JSON [Trade]. 엔진 출력
  equity              TEXT NOT NULL,   -- JSON [["YYYY-MM-DD", int], ...]. 엔진 출력
  summary             TEXT NOT NULL,   -- JSON. 평가기 출력
  created_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_user ON runs(user_id, id);

PRAGMA user_version = 2;
"""


def db_path() -> Path:
    """환경변수 AUTOTRADE_DB가 있으면 그 경로, 없으면 apps/api/data/autotrade.db."""
    env = os.environ.get("AUTOTRADE_DB")
    return Path(env) if env else DEFAULT_DB_PATH


def utc_now() -> str:
    """ISO8601 UTC, 'Z' 끝 (초 단위)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """시작 시 스키마 생성 + 로컬 사용자 보장 (INSERT OR IGNORE).

    테이블이 있는데 스키마 버전이 다르면 멈춘다 (D18). 자동 삭제·ALTER·백필 없음.
    """
    conn = connect()
    try:
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        has_tables = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='harness_versions'"
        ).fetchone()
        if has_tables and current != SCHEMA_VERSION:
            raise RuntimeError(
                f"DB 스키마 v{current} != v{SCHEMA_VERSION}: {db_path()} 를 지우고 다시 시작하세요 (D18)"
            )
        with conn:
            conn.executescript(SCHEMA)
            conn.execute(
                "INSERT OR IGNORE INTO users (id, created_at) VALUES (?, ?)",
                (LOCAL_USER_ID, utc_now()),
            )
    finally:
        conn.close()
