"""사용자 설정: 자동 적용 스위치 (D24·D55·D60·D63). 하네스 files 밖.

auto_apply_log는 추가만. 행이 없으면 꺼짐, 값이 바뀔 때만 1행.
쓰기(set_auto_apply)를 부르는 곳은 routes.py의 PUT /api/settings/auto-apply 핸들러뿐 (테스트로 강제, D66).
proposals.py는 읽기만. proposer·guardrails·versions·runs·backtest·harness_builder는 이 파일을 import하지 않는다.
"""
from __future__ import annotations

import sqlite3

from .db import utc_now


def auto_apply_switch(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    """가장 최근 스위치 기록 (id, enabled), 없으면 None (= 꺼짐)."""
    return conn.execute(
        "SELECT id, enabled FROM auto_apply_log WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (user_id,),
    ).fetchone()


def auto_apply_enabled(conn: sqlite3.Connection, user_id: int) -> bool:
    row = auto_apply_switch(conn, user_id)
    return row is not None and bool(row["enabled"])


def set_auto_apply(conn: sqlite3.Connection, user_id: int, enabled: bool) -> bool:
    """지금 값과 다를 때만 1행 추가 (D55·D63). 바뀐 뒤 값을 돌려준다."""
    with conn:
        if auto_apply_enabled(conn, user_id) != enabled:
            conn.execute(
                "INSERT INTO auto_apply_log (user_id, enabled, created_at) VALUES (?, ?, ?)",
                (user_id, 1 if enabled else 0, utc_now()),
            )
    return auto_apply_enabled(conn, user_id)
