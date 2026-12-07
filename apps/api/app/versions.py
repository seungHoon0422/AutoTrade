"""새 하네스 버전 INSERT 한 곳 (D8·D54). docs/steps/S5a.arch.md 5절.

append()는 호출하는 쪽 트랜잭션 안에서 부른다. 기존 행은 UPDATE·DELETE 없음, 지금 버전 = 최대 version.
INSERT INTO harness_versions는 routes.py(진단 v1)와 이 파일뿐 (테스트로 강제).
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .db import utc_now


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def current(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    """지금 버전 행 (최대 version), 없으면 None."""
    return conn.execute(
        "SELECT id, version, files, meta FROM harness_versions WHERE user_id = ? ORDER BY version DESC LIMIT 1",
        (user_id,),
    ).fetchone()


def append(
    conn: sqlite3.Connection, user_id: int, files: dict[str, str], source: str, meta: dict[str, Any]
) -> sqlite3.Row:
    """version = 최대 + 1, parent = 지금 버전. 새 행을 돌려준다.

    같은 트랜잭션에서 다른 열린 제안(기준 버전이 새 버전이 아닌 것)을 expired(auto)로 닫는다.
    meta["proposal_id"]가 있으면 그 제안은 호출한 쪽이 끝 상태를 남기므로 건너뛴다.
    """
    parent = current(conn, user_id)
    if parent is None:
        raise ValueError("no parent version")  # 진단 v1은 routes.py가 만든다
    version = parent["version"] + 1
    cur = conn.execute(
        """
        INSERT INTO harness_versions (user_id, version, parent_id, source, files, meta, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, version, parent["id"], source, _dumps(files), _dumps(meta), utc_now()),
    )
    new_id = cur.lastrowid
    _expire_open(conn, user_id, new_id, version, meta.get("proposal_id"))
    return conn.execute(
        "SELECT id, version, parent_id, source, files, meta, created_at FROM harness_versions WHERE id = ?",
        (new_id,),
    ).fetchone()


def _expire_open(
    conn: sqlite3.Connection, user_id: int, new_id: int, version: int, keep_proposal_id: int | None
) -> None:
    """열린 제안(끝 상태 행 없음) 중 기준 버전이 새 버전이 아닌 것 → expired (auto)."""
    rows = conn.execute(
        """
        SELECT p.id FROM proposals p
        WHERE p.user_id = ? AND p.base_version_id != ? AND NOT EXISTS (
          SELECT 1 FROM proposal_events e
          WHERE e.proposal_id = p.id AND e.status IN ('rejected','approved','auto_applied','expired')
        )
        """,
        (user_id, new_id),
    ).fetchall()
    detail = _dumps({"reason": "version_changed", "version": version})
    for row in rows:
        if row["id"] == keep_proposal_id:
            continue
        conn.execute(
            """
            INSERT INTO proposal_events (proposal_id, status, actor, applied_version_id, detail, created_at)
            VALUES (?, 'expired', 'auto', NULL, ?, ?)
            """,
            (row["id"], detail, utc_now()),
        )
