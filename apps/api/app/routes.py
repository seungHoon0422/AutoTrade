"""S1 API: POST /api/onboarding, GET /api/agent (D11·D12·D13)."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import harness_builder
from .db import LOCAL_USER_ID, connect, utc_now

router = APIRouter(prefix="/api")


def current_user_id() -> int:
    """로그인 도입 시 이 함수만 교체한다 (D12)."""
    return LOCAL_USER_ID


class OnboardingIn(BaseModel):
    experience: Literal["beginner", "intermediate", "expert"]
    risk: Literal["conservative", "balanced", "aggressive"]
    market: Literal["kr", "us"]


def _current_agent(conn: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT hv.version, hv.created_at, hv.files, u.experience, u.risk, u.market
        FROM harness_versions hv JOIN users u ON u.id = hv.user_id
        WHERE hv.user_id = ?
        ORDER BY hv.version DESC LIMIT 1
        """,
        (user_id,),
    ).fetchone()
    if row is None:
        return None
    profile = {"experience": row["experience"], "risk": row["risk"], "market": row["market"]}
    files = json.loads(row["files"])
    return {
        "version": row["version"],
        "created_at": row["created_at"],
        "profile": profile,
        "key_values": harness_builder.key_values(files),
        "basis": harness_builder.basis(profile),
    }


@router.get("/agent")
def get_agent(user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    conn = connect()
    try:
        return {"agent": _current_agent(conn, user_id)}
    finally:
        conn.close()


@router.post("/onboarding", status_code=201)
def post_onboarding(body: OnboardingIn, user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    profile = body.model_dump()
    files = harness_builder.build_files(profile)
    conn = connect()
    try:
        exists = conn.execute(
            "SELECT 1 FROM harness_versions WHERE user_id = ? LIMIT 1", (user_id,)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="agent_exists")
        try:
            with conn:  # 한 트랜잭션: 프로필 UPDATE + v1 INSERT
                conn.execute(
                    "UPDATE users SET experience = ?, risk = ?, market = ? WHERE id = ?",
                    (profile["experience"], profile["risk"], profile["market"], user_id),
                )
                conn.execute(
                    """
                    INSERT INTO harness_versions (user_id, version, parent_id, source, files, created_at)
                    VALUES (?, 1, NULL, 'onboarding', ?, ?)
                    """,
                    (user_id, json.dumps(files, ensure_ascii=False, sort_keys=True), utc_now()),
                )
        except sqlite3.IntegrityError:  # 동시 요청으로 v1이 먼저 생긴 경우
            raise HTTPException(status_code=409, detail="agent_exists") from None
        return {"agent": _current_agent(conn, user_id)}
    finally:
        conn.close()
