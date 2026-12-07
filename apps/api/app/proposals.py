"""제안 조립·저장·상태 전이 한 곳 (D49~D52·D56). docs/steps/S5a.arch.md 3·4절.

S5a: 생성(after_run) → 거절. S5b: 검증(validate) → 승인(approve). S5c 자동 적용은 그 스텝에서 더한다.
proposal_events INSERT는 이 파일과 versions.py(만료)에만 (테스트로 강제).
"""
from __future__ import annotations

import difflib
import json
import re
import sqlite3
from typing import Any

from . import backtest, proposer, runs, versions
from .db import utc_now
from .guardrails import changes
from .prices import PriceError, PriceSource
from .runs import prices_hash

OPEN = ("pending", "held")
FINAL = ("rejected", "approved", "auto_applied", "expired")


class ProposalNotFound(Exception):
    """없거나 남의 제안."""


class NotOpen(Exception):
    """이미 끝난 제안 (거절·승인·자동 적용·만료)."""


class AlreadyValidated(Exception):
    """검증 실행이 이미 있음 (제안당 1번)."""


class NotValidated(Exception):
    """검증 실행 없이 승인 (D42)."""


class Stale(Exception):
    """제안의 기준 버전이 지금 버전이 아님."""


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def apply_change(files: dict[str, str], change: dict[str, Any]) -> dict[str, str]:
    """strategy.yaml에서 그 키 줄이 정확히 1개이고 값이 from일 때 값만 바꾼 files (D50). 아니면 StrategyError.

    줄 교체라 주석·순서가 그대로다. 결과는 parse_strategy를 통과하고 그 키가 to여야 한다.
    """
    text = files[change["file"]]
    key = change["path"].split(".")[-1]
    pattern = re.compile(rf"^(\s+{re.escape(key)}:[ \t]*)(\S+)(.*)$", re.MULTILINE)
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise backtest.StrategyError(f"{key} 줄이 {len(matches)}개")
    m = matches[0]
    if m.group(2) != str(change["from"]):
        raise backtest.StrategyError(f"{key} 값 {m.group(2)!r} != from {change['from']!r}")
    new_text = text[: m.start(2)] + str(change["to"]) + text[m.end(2):]
    parsed = backtest.parse_strategy(new_text)
    if getattr(parsed, key) != change["to"]:
        raise backtest.StrategyError(f"{key} 적용 후 값이 다름")
    return {**files, change["file"]: new_text}


def _diff(before: dict[str, str], after: dict[str, str]) -> str:
    out: list[str] = []
    for path in sorted(set(before) | set(after)):
        out.extend(difflib.unified_diff(
            before.get(path, "").splitlines(keepends=True),
            after.get(path, "").splitlines(keepends=True),
            fromfile=f"a/{path}", tofile=f"b/{path}",
        ))
    return "".join(out)


def _has_open(conn: sqlite3.Connection, user_id: int) -> bool:
    """열린 제안(pending·held) = 끝 상태 행이 없는 제안."""
    row = conn.execute(
        f"""
        SELECT 1 FROM proposals p
        WHERE p.user_id = ? AND NOT EXISTS (
          SELECT 1 FROM proposal_events e
          WHERE e.proposal_id = p.id AND e.status IN ({",".join("?" * len(FINAL))})
        ) LIMIT 1
        """,
        (user_id, *FINAL),
    ).fetchone()
    return row is not None


def after_run(conn: sqlite3.Connection, user_id: int, run_id: int, source: PriceSource) -> int | None:
    """모의매매 실행 커밋 뒤 별도 트랜잭션 (D51). 새 제안 id 또는 None.

    조건이 안 맞거나 실패하면 예외 없이 None ("끝"). run 응답은 그대로다.
    """
    # 1. 열린 제안이 있으면 끝 (사용자당 1건)
    if _has_open(conn, user_id):
        return None

    # 2. run 행 + 기준 버전 files
    row = conn.execute(
        """
        SELECT r.harness_version_id, r.inputs, r.trades, r.equity, h.files
        FROM runs r JOIN harness_versions h ON h.id = r.harness_version_id
        WHERE r.id = ? AND r.user_id = ? AND r.kind = 'backtest'
        """,
        (run_id, user_id),
    ).fetchone()
    if row is None:
        return None
    inputs = json.loads(row["inputs"])
    trades = json.loads(row["trades"])
    equity = json.loads(row["equity"])
    files = json.loads(row["files"])
    try:
        strategy = backtest.parse_strategy(files["strategy.yaml"])
    except backtest.StrategyError:
        return None

    # 3. 시세를 다시 읽고 run의 지문과 같을 때만 마지막 종가를 쓴다
    codes = [s["code"] for s in inputs["symbols"]]
    period = inputs["period"]
    try:
        prices = source.closes(inputs["market"], codes, period["start"], period["end"])
    except PriceError:
        return None
    if prices_hash(prices) != inputs["prices"]["hash"]:
        return None
    last_day = equity[-1][0]  # 엔진 "end"와 같은 날
    last_closes: dict[str, float] = {}
    for code in codes:
        closes = dict(prices[code])
        if last_day in closes:
            last_closes[code] = closes[last_day]
    names = {s["code"]: s["name"] for s in inputs["symbols"]}

    # 4. 생성기
    draft = proposer.propose(trades, strategy, last_closes, names, int(period["start"][:4]))
    if draft is None:
        return None

    # 5. 바꿀 수 있는 키·범위 (가드레일)
    change = draft["change"]
    try:
        changes.check_change(change)
    except changes.ChangeRejected:
        return None

    # 6. 적용해 보고 전략이 읽히는지
    try:
        new_files = apply_change(files, change)
    except backtest.StrategyError:
        return None

    # 7. 저장. 같은 버전에 같은 변경이면 UNIQUE 충돌 → 끝 (이미 낸 제안)
    body = {k: draft[k] for k in ("problem", "expected", "risk", "steps")}
    try:
        with conn:
            cur = conn.execute(
                """
                INSERT INTO proposals (user_id, base_version_id, evidence_run_id, evidence_trades,
                  change, diff, body, generator, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, row["harness_version_id"], run_id, _dumps(draft["evidence_trades"]),
                 _dumps(change), _diff(files, new_files), _dumps(body), proposer.GENERATOR, utc_now()),
            )
    except sqlite3.IntegrityError:
        return None
    return cur.lastrowid


def _to_proposal(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """API 응답 Proposal (arch 6절). diff·generator·detail 원문은 넣지 않는다."""
    event = conn.execute(
        """
        SELECT e.status, e.actor, e.created_at, h.version AS applied_version
        FROM proposal_events e LEFT JOIN harness_versions h ON h.id = e.applied_version_id
        WHERE e.proposal_id = ? ORDER BY e.id DESC LIMIT 1
        """,
        (row["id"],),
    ).fetchone()
    change = json.loads(row["change"])
    body = json.loads(row["body"])
    inputs = json.loads(row["inputs"])
    trades = json.loads(row["trades"])
    s = inputs["strategy"]
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "base_version": row["base_version"],
        "status": event["status"] if event else "pending",
        "decided": (
            {"by": event["actor"], "at": event["created_at"], "applied_version": event["applied_version"]}
            if event else None
        ),
        "change": {"key": change["path"].split(".")[-1], "from": change["from"], "to": change["to"]},
        "position_krw": round(inputs["capital_krw"] * s["position_size_pct"] / 100),  # 금액 설명용
        "problem": body["problem"],
        "expected": body["expected"],
        "risk": body["risk"],
        "steps": body["steps"],
        # 날짜는 근거 실행 trades에서 (링크 글자 "1월 6일 기록 보기"용)
        "evidence": [
            {"run_id": row["evidence_run_id"], "t": t, "date": trades[t]["date"]}
            for t in json.loads(row["evidence_trades"])
        ],
        "validation": _validation(conn, row),
    }


def _validation(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any] | None:
    """지금 = 근거 실행 summary, 제안대로 = 검증 실행 summary (D53). 검증 전이면 None."""
    v = conn.execute("SELECT id, summary FROM runs WHERE proposal_id = ? AND kind = 'validation'",
                     (row["id"],)).fetchone()
    if v is None:
        return None
    keys = ("final_krw", "pnl_krw", "pnl_pct")
    current = json.loads(row["summary"])
    proposed = json.loads(v["summary"])
    return {"run_id": v["id"], "current": {k: current[k] for k in keys},
            "proposed": {k: proposed[k] for k in keys}}


def _get(conn: sqlite3.Connection, where: str, params: tuple) -> dict[str, Any] | None:
    row = conn.execute(
        f"""
        SELECT p.id, p.created_at, p.change, p.body, p.evidence_run_id, p.evidence_trades,
               h.version AS base_version, r.inputs, r.trades, r.summary
        FROM proposals p
        JOIN harness_versions h ON h.id = p.base_version_id
        JOIN runs r ON r.id = p.evidence_run_id
        WHERE {where}
        """,
        params,
    ).fetchone()
    return None if row is None else _to_proposal(conn, row)


def latest(conn: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
    """가장 최근 제안 1건 (상태 무관), 없으면 None (D56)."""
    return _get(conn, "p.user_id = ? ORDER BY p.id DESC LIMIT 1", (user_id,))


def reject(conn: sqlite3.Connection, user_id: int, proposal_id: int) -> dict[str, Any]:
    """열린 제안 → rejected (user). 규칙은 그대로. ProposalNotFound / NotOpen."""
    current = _get(conn, "p.id = ? AND p.user_id = ?", (proposal_id, user_id))
    if current is None:
        raise ProposalNotFound()
    if current["status"] not in OPEN:
        raise NotOpen()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO proposal_events (proposal_id, status, actor, applied_version_id, detail, created_at)
                VALUES (?, 'rejected', 'user', NULL, '{}', ?)
                """,
                (proposal_id, utc_now()),
            )
    except sqlite3.IntegrityError:  # 동시 요청으로 이미 끝난 경우 (DB 제약이 한 번 더 막음)
        raise NotOpen() from None
    return _get(conn, "p.id = ?", (proposal_id,))  # type: ignore[return-value]


def _row(conn: sqlite3.Connection, user_id: int, proposal_id: int) -> sqlite3.Row:
    """그 사용자의 제안 저장 행 + 기준 버전 files·meta + 근거 실행 inputs. 없거나 남의 것이면 ProposalNotFound."""
    row = conn.execute(
        """
        SELECT p.id, p.base_version_id, p.change, h.files, h.meta, r.inputs
        FROM proposals p
        JOIN harness_versions h ON h.id = p.base_version_id
        JOIN runs r ON r.id = p.evidence_run_id
        WHERE p.id = ? AND p.user_id = ?
        """,
        (proposal_id, user_id),
    ).fetchone()
    if row is None:
        raise ProposalNotFound()
    return row


def _applied_files(row: sqlite3.Row) -> dict[str, str]:
    """기준 버전 files + 제안 변경. 범위 검사(가드레일) → 줄 교체 → parse_strategy (D50·D52).
    ChangeRejected·StrategyError는 둘 다 StrategyError로 (조건 바뀜 쪽)."""
    change = json.loads(row["change"])
    try:
        changes.check_change(change)
    except changes.ChangeRejected as e:
        raise backtest.StrategyError(str(e)) from None
    return apply_change(json.loads(row["files"]), change)


def validate(conn: sqlite3.Connection, user_id: int, proposal_id: int, source: PriceSource) -> dict[str, Any]:
    """열린 제안을 같은 기간·금액·종목 후보로 다시 계산해 runs kind='validation' 1행 (D53).

    ProposalNotFound / NotOpen / AlreadyValidated / runs.ConditionsChanged / StrategyError / PriceError.
    """
    row = _row(conn, user_id, proposal_id)
    current = _get(conn, "p.id = ?", (proposal_id,))
    assert current is not None
    if current["status"] not in OPEN:
        raise NotOpen()
    if current["validation"] is not None:
        raise AlreadyValidated()
    files = _applied_files(row)
    try:
        runs.execute_validation(conn, user_id, proposal_id, row["base_version_id"], files,
                                json.loads(row["inputs"]), source)
    except sqlite3.IntegrityError:  # 동시 요청으로 먼저 생긴 경우 (runs_one_validation)
        raise AlreadyValidated() from None
    return _get(conn, "p.id = ?", (proposal_id,))  # type: ignore[return-value]


def approve(conn: sqlite3.Connection, user_id: int, proposal_id: int) -> dict[str, Any]:
    """검증 붙은 열린 제안 → 새 버전(source='proposal', by='user') + approved (D42·D54).

    한 트랜잭션: versions.append(다른 열린 제안 만료 포함) + approved 행. ProposalNotFound / NotOpen /
    NotValidated / Stale. 결과가 낮아도 막지 않는다(사용자 판단).
    """
    row = _row(conn, user_id, proposal_id)
    current = _get(conn, "p.id = ?", (proposal_id,))
    assert current is not None
    if current["status"] not in OPEN:
        raise NotOpen()
    if current["validation"] is None:
        raise NotValidated()
    now = versions.current(conn, user_id)
    if now is None or now["id"] != row["base_version_id"]:
        raise Stale()
    files = _applied_files(row)
    base_meta = json.loads(row["meta"])
    meta = {"profile": base_meta["profile"], "basis": base_meta["basis"], "proposal_id": proposal_id, "by": "user"}
    try:
        with conn:
            new = versions.append(conn, user_id, files, "proposal", meta)
            conn.execute(
                """
                INSERT INTO proposal_events (proposal_id, status, actor, applied_version_id, detail, created_at)
                VALUES (?, 'approved', 'user', ?, '{}', ?)
                """,
                (proposal_id, new["id"], utc_now()),
            )
    except sqlite3.IntegrityError:  # 동시 요청: 버전 번호 또는 끝 상태 충돌 → 롤백됨
        raise NotOpen() from None
    return _get(conn, "p.id = ?", (proposal_id,))  # type: ignore[return-value]
