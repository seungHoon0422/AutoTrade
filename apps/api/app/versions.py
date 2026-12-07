"""새 하네스 버전 INSERT 한 곳 (D8·D54). docs/steps/S5a.arch.md 5절.

append()는 호출하는 쪽 트랜잭션 안에서 부른다. 기존 행은 UPDATE·DELETE 없음, 지금 버전 = 최대 version.
INSERT INTO harness_versions는 routes.py(진단 v1)와 이 파일뿐 (테스트로 강제).
S6a history(): 이력 읽기. S6b rollback(): 되돌리기 (append 한 곳을 탄다).
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import harness_builder
from .db import utc_now


class InvalidTarget(Exception):
    """되돌릴 버전이 없거나(남의 것 포함) 지금 버전."""


class NoChange(Exception):
    """대상 files가 지금 files와 같음."""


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


def rollback(conn: sqlite3.Connection, user_id: int, to_version: int) -> sqlite3.Row:
    """대상 버전 files를 글자 그대로 복사한 새 버전 (D8·D54, S5a.arch 5절). 기존 행 불변.

    meta = 대상 profile·basis + rollback_to + by='user'. 열린 제안은 append()가 같은 트랜잭션에서 만료.
    부르기 전에 에이전트가 있어야 한다(없으면 ValueError). InvalidTarget / NoChange.
    """
    now = current(conn, user_id)
    if now is None:
        raise ValueError("no agent")
    target = conn.execute(
        "SELECT version, files, meta FROM harness_versions WHERE user_id = ? AND version = ?",
        (user_id, to_version),
    ).fetchone()
    if target is None or target["version"] == now["version"]:
        raise InvalidTarget()
    if target["files"] == now["files"]:
        raise NoChange()
    files = json.loads(target["files"])
    if _dumps(files) != target["files"]:  # 저장 형식이 다르면 글자 그대로가 깨진다 (D54)
        raise InvalidTarget()
    target_meta = json.loads(target["meta"])
    meta = {"profile": target_meta["profile"], "basis": target_meta["basis"],
            "rollback_to": to_version, "by": "user"}
    try:
        with conn:
            return append(conn, user_id, files, "rollback", meta)
    except sqlite3.IntegrityError:  # 동시 요청으로 같은 번호가 먼저 생김 → 롤백됨
        raise InvalidTarget() from None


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


def history(conn: sqlite3.Connection, user_id: int) -> list[dict[str, Any]]:
    """변경 이력 (S6a, arch 6절 HistoryItem). 최신순, 에이전트 없으면 []. 읽기만.

    한 줄 = 버전 1개. 거절·보류·만료 제안은 규칙을 바꾸지 않아 줄이 없다.
    "proposal_id"는 부르는 쪽(routes)이 제안 응답으로 바꾼다 (versions는 proposals를 import하지 않는다).
    """
    rows = conn.execute(
        """
        SELECT id, version, parent_id, source, files, meta, created_at FROM harness_versions
        WHERE user_id = ? ORDER BY version DESC
        """,
        (user_id,),
    ).fetchall()
    kv_by_id = {r["id"]: harness_builder.key_values(json.loads(r["files"])) for r in rows}
    items: list[dict[str, Any]] = []
    for r in rows:
        meta = json.loads(r["meta"])
        kv = kv_by_id[r["id"]]
        parent = kv_by_id.get(r["parent_id"]) if r["parent_id"] is not None else None
        items.append({
            "version": r["version"],
            "created_at": r["created_at"],
            "source": r["source"],
            "by": meta.get("by"),  # onboarding = None
            # 무엇이 바뀌었나 = 부모와 key_values 비교 (D54). 진단 = []
            "changes": [] if parent is None else [
                {"key": k, "from": parent[k], "to": kv[k]}
                for k in harness_builder.KEY_VALUE_KEYS if parent[k] != kv[k]
            ],
            "key_values": kv,
            "rollback_to": meta.get("rollback_to"),
            "proposal_id": meta.get("proposal_id"),
            "after": _after(conn, user_id, r["id"]),
        })
    return items


def _after(conn: sqlite3.Connection, user_id: int, version_id: int) -> dict[str, Any] | None:
    """이 버전으로 돌린 가장 최근 모의매매 (kind='backtest'만, 검증 실행 제외). 없으면 None."""
    row = conn.execute(
        """
        SELECT id, inputs, summary FROM runs
        WHERE user_id = ? AND harness_version_id = ? AND kind = 'backtest'
        ORDER BY id DESC LIMIT 1
        """,
        (user_id, version_id),
    ).fetchone()
    if row is None:
        return None
    summary = json.loads(row["summary"])
    return {
        "run_id": row["id"],
        "final_krw": summary["final_krw"],
        "pnl_krw": summary["pnl_krw"],
        "pnl_pct": summary["pnl_pct"],
        "period_start": json.loads(row["inputs"])["period"]["start"],
    }
