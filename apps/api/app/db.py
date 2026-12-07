"""SQLite 연결·스키마 (D9). 표준 라이브러리 sqlite3만 쓴다."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "autotrade.db"

LOCAL_USER_ID = 1  # D12: 로컬 사용자 1명

SCHEMA_VERSION = 3  # D18·D33·D48: 기존 테이블의 컬럼·제약이 바뀔 때 +1 (테이블 추가만이면 유지), SCHEMA 끝의 PRAGMA 값과 같게

# S5a~S6b 몫을 한 번에 (D43·D48, docs/steps/S5a.arch.md 1절). 구현은 각 스텝에서.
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
  parent_id   INTEGER REFERENCES harness_versions(id),   -- 직전 "지금" 버전
  source      TEXT NOT NULL CHECK (source IN ('onboarding','proposal','rollback')),
  files       TEXT NOT NULL,                 -- JSON {경로: 텍스트}. AI 수정 영역, S5 diff 대상
  meta        TEXT NOT NULL,                 -- JSON {"profile":{...},"basis":{...}, ...}. 서버만 INSERT 때 씀 (D16·D54)
  created_at  TEXT NOT NULL,
  UNIQUE (user_id, version)
);

-- 실행 기록 (D28). 추가만 — UPDATE·DELETE 없음. validation은 제안 검증 (D53, S5b)
CREATE TABLE IF NOT EXISTS runs (
  id                  INTEGER PRIMARY KEY,
  user_id             INTEGER NOT NULL REFERENCES users(id),
  harness_version_id  INTEGER NOT NULL REFERENCES harness_versions(id),   -- validation이면 제안의 기준 버전
  kind                TEXT NOT NULL CHECK (kind IN ('backtest','validation')),
  proposal_id         INTEGER REFERENCES proposals(id),                    -- validation만
  inputs              TEXT NOT NULL,   -- JSON. 재현에 필요한 입력 전부
  trades              TEXT NOT NULL,   -- JSON [Trade]. 엔진 출력
  equity              TEXT NOT NULL,   -- JSON [["YYYY-MM-DD", int], ...]. 엔진 출력
  summary             TEXT NOT NULL,   -- JSON. 평가기 출력
  created_at          TEXT NOT NULL,
  CHECK ((kind = 'validation') = (proposal_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS runs_user ON runs(user_id, id);
CREATE UNIQUE INDEX IF NOT EXISTS runs_one_validation ON runs(proposal_id) WHERE proposal_id IS NOT NULL;

-- 제안 본문. 추가만, 불변 (D49·D50)
CREATE TABLE IF NOT EXISTS proposals (
  id               INTEGER PRIMARY KEY,
  user_id          INTEGER NOT NULL REFERENCES users(id),
  base_version_id  INTEGER NOT NULL REFERENCES harness_versions(id),   -- 이 버전을 보고 만든 제안
  evidence_run_id  INTEGER NOT NULL REFERENCES runs(id),               -- 근거 실행 (kind='backtest')
  evidence_trades  TEXT NOT NULL,      -- JSON [순번, ...]. 주소 = (evidence_run_id, 순번) (D39)
  change           TEXT NOT NULL,      -- JSON {"file","path","from","to"}. 키 1개. sort_keys로 정규화
  diff             TEXT NOT NULL,      -- unified diff 텍스트. 기록용, 응답에 안 넣음
  body             TEXT NOT NULL,      -- JSON {"problem","expected","risk","steps":[{"kind","text"}]}
  generator        TEXT NOT NULL,      -- 만든 것 이름@버전
  created_at       TEXT NOT NULL,
  UNIQUE (base_version_id, change)     -- 같은 버전에 같은 변경은 한 번만 (거절한 것 다시 안 냄)
);

-- 제안 상태 변화. 추가만. 행이 없으면 pending (D49)
CREATE TABLE IF NOT EXISTS proposal_events (
  id                  INTEGER PRIMARY KEY,
  proposal_id         INTEGER NOT NULL REFERENCES proposals(id),
  status              TEXT NOT NULL CHECK (status IN ('rejected','approved','auto_applied','held','expired')),
  actor               TEXT NOT NULL CHECK (actor IN ('user','auto')),
  applied_version_id  INTEGER REFERENCES harness_versions(id),   -- 적용 후 버전
  detail              TEXT NOT NULL,                             -- JSON
  created_at          TEXT NOT NULL,
  CHECK ((status IN ('rejected','approved')) = (actor = 'user')),
  CHECK ((status IN ('approved','auto_applied')) = (applied_version_id IS NOT NULL)),
  UNIQUE (proposal_id, status)
);
CREATE UNIQUE INDEX IF NOT EXISTS proposal_events_final ON proposal_events(proposal_id)
  WHERE status IN ('rejected','approved','auto_applied','expired');   -- 끝 상태는 하나뿐

-- 자동 적용 스위치 기록. 추가만. 행이 없으면 꺼짐 (D55, S5c)
CREATE TABLE IF NOT EXISTS auto_apply_log (
  id          INTEGER PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES users(id),
  enabled     INTEGER NOT NULL CHECK (enabled IN (0, 1)),
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS auto_apply_log_user ON auto_apply_log(user_id, id);

PRAGMA user_version = 3;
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

    테이블이 있는데 스키마 버전이 다르면 멈춘다 (D18·D48). 자동 삭제·이동·ALTER·백필 없음.
    """
    conn = connect()
    try:
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        has_tables = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='harness_versions'"
        ).fetchone()
        if has_tables and current != SCHEMA_VERSION:
            raise RuntimeError(
                f"DB 스키마 v{current} != v{SCHEMA_VERSION}: {db_path()} 를 다른 이름으로 옮기고 다시 시작하세요 (D18)"
            )
        with conn:
            conn.executescript(SCHEMA)
            conn.execute(
                "INSERT OR IGNORE INTO users (id, created_at) VALUES (?, ?)",
                (LOCAL_USER_ID, utc_now()),
            )
    finally:
        conn.close()
