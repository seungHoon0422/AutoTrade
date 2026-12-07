"""실행 1회 조립 (D28·D32): 하네스 읽기 → 조건·종목 → 시세 → 엔진 → 평가 → INSERT.

예외가 나면 INSERT 없음. 시세 캐시는 prices.py 규칙으로 이미 all-or-nothing.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from . import backtest, guardrails
from .db import utc_now
from .guardrails import evaluate
from .prices import Bar, PriceError, PriceSource


class NoAgent(Exception):
    """하네스 버전이 없음 (진단 전)."""


def prices_hash(prices: dict[str, list[Bar]]) -> str:
    blob = json.dumps(
        {c: [[d, p] for d, p in bars] for c, bars in prices.items()},
        sort_keys=True,
        separators=(",", ":"),
    )
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class ConditionsChanged(Exception):
    """검증 실행의 계산 조건이 근거 실행과 다름 (D53). INSERT 없음."""


# 근거 실행과 같아야 하는 inputs 값 (D53). 다른 건 바꾼 키 하나뿐 (절대 규칙 3)
SAME_CONDITIONS = ("engine_version", "period", "capital_krw", "universe_as_of", "price_source")


def _conditions(strategy: backtest.Strategy, source: PriceSource) -> dict[str, Any]:
    """시세를 받기 전에 정해지는 계산 조건 (기간·금액·종목 후보 = 가드레일)."""
    cond = guardrails.backtest()
    uni = guardrails.universe(strategy.market)
    return {
        "engine_version": backtest.ENGINE_VERSION,
        "period": {"start": cond["period"]["start"], "end": cond["period"]["end"]},
        "capital_krw": cond["capital_krw"],
        "universe_as_of": uni["as_of"],
        "price_source": source.name,
        "symbols": backtest.pick_symbols(strategy, uni["symbols"]),
    }


def _same(inputs: dict[str, Any], key: str) -> Any:
    return inputs["prices"]["source"] if key == "price_source" else inputs[key]


def _compute(strategy: backtest.Strategy, c: dict[str, Any], source: PriceSource) -> tuple[dict, dict, dict]:
    """시세 → 엔진 → 평가 → (inputs, out, summary). PriceError."""
    symbols = c["symbols"]
    codes = [s["code"] for s in symbols]
    start, end = c["period"]["start"], c["period"]["end"]
    prices = source.closes(strategy.market, codes, start, end)
    try:
        out = backtest.run(strategy, prices, codes, c["capital_krw"])
    except backtest.NoTradingDays as e:  # 시세에 겹치는 날이 없음 → 시세 실패와 같이 다룬다
        raise PriceError(str(e)) from None
    summ = evaluate.summary(out["equity"], c["capital_krw"])
    inputs = {
        "engine_version": c["engine_version"],
        "period": c["period"],
        "capital_krw": c["capital_krw"],
        "market": strategy.market,
        "universe_as_of": c["universe_as_of"],
        "strategy": {
            "entry": strategy.entry,
            "pick": strategy.pick,
            "max_positions": strategy.max_positions,
            "position_size_pct": strategy.position_size_pct,
            "stop_loss_pct": strategy.stop_loss_pct,
        },
        "symbols": symbols,
        "prices": {"source": source.name, "hash": prices_hash(prices)},
    }
    return inputs, out, summ


def execute(conn: sqlite3.Connection, user_id: int, source: PriceSource) -> dict[str, Any]:
    """새로 계산해 runs 1행 INSERT → Run. NoAgent / StrategyError / PriceError."""
    hv = conn.execute(
        "SELECT id, files FROM harness_versions WHERE user_id = ? ORDER BY version DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    if hv is None:
        raise NoAgent()
    strategy = backtest.parse_strategy(json.loads(hv["files"])["strategy.yaml"])
    inputs, out, summ = _compute(strategy, _conditions(strategy, source), source)
    with conn:
        cur = conn.execute(
            """
            INSERT INTO runs (user_id, harness_version_id, kind, inputs, trades, equity, summary, created_at)
            VALUES (?, ?, 'backtest', ?, ?, ?, ?, ?)
            """,
            (user_id, hv["id"], _dumps(inputs), _dumps(out["trades"]), _dumps(out["equity"]),
             _dumps(summ), utc_now()),
        )
    return _get(conn, "r.id = ?", (cur.lastrowid,))


def execute_validation(
    conn: sqlite3.Connection,
    user_id: int,
    proposal_id: int,
    base_version_id: int,
    files: dict[str, str],
    evidence_inputs: dict[str, Any],
    source: PriceSource,
) -> int:
    """검증 실행 (D53): files(= 기준 files + 제안 변경)로 같은 경로를 돌려 kind='validation' 1행 → run id.

    근거 실행과 SAME_CONDITIONS가 하나라도 다르면 시세를 받기 전에 ConditionsChanged (INSERT 없음).
    StrategyError / PriceError / sqlite3.IntegrityError(제안당 1번, runs_one_validation).
    """
    strategy = backtest.parse_strategy(files["strategy.yaml"])
    c = _conditions(strategy, source)
    if strategy.market != evidence_inputs["market"]:
        raise ConditionsChanged("market")
    for key in SAME_CONDITIONS:
        if c[key] != _same(evidence_inputs, key):
            raise ConditionsChanged(key)
    inputs, out, summ = _compute(strategy, c, source)
    with conn:
        cur = conn.execute(
            """
            INSERT INTO runs (user_id, harness_version_id, kind, proposal_id, inputs, trades, equity, summary,
              created_at)
            VALUES (?, ?, 'validation', ?, ?, ?, ?, ?, ?)
            """,
            (user_id, base_version_id, proposal_id, _dumps(inputs), _dumps(out["trades"]),
             _dumps(out["equity"]), _dumps(summ), utc_now()),
        )
    return cur.lastrowid


def latest(conn: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
    """사용자의 가장 최근 모의매매 실행 → Run, 없으면 None. 검증 실행은 안 본다 (D53)."""
    return _get(conn, "r.user_id = ? AND r.kind = 'backtest' ORDER BY r.id DESC LIMIT 1", (user_id,))


def by_id(conn: sqlite3.Connection, user_id: int, run_id: int) -> dict[str, Any] | None:
    """그 사용자의 그 모의매매 실행 → Run. 없거나 남의 것이거나 검증 실행이면 None (D39·D53)."""
    return _get(conn, "r.id = ? AND r.user_id = ? AND r.kind = 'backtest'", (run_id, user_id))


def equity_of(conn: sqlite3.Connection, user_id: int, run_id: int) -> list[list[Any]] | None:
    """그 사용자의 그 모의매매 실행의 날마다 자산 [[date, krw], ...] 저장값 그대로 (S8 홈 그래프).
    없거나 남의 것이거나 검증 실행이면 None. Run 응답은 넓히지 않는다."""
    row = conn.execute(
        "SELECT equity FROM runs WHERE id = ? AND user_id = ? AND kind = 'backtest'", (run_id, user_id)
    ).fetchone()
    return None if row is None else json.loads(row["equity"])


def _get(conn: sqlite3.Connection, where: str, params: tuple) -> dict[str, Any] | None:
    row = conn.execute(
        f"""
        SELECT r.id, r.inputs, r.trades, r.equity, r.summary, r.created_at, h.version AS harness_version
        FROM runs r JOIN harness_versions h ON h.id = r.harness_version_id
        WHERE {where}
        """,
        params,
    ).fetchone()
    return None if row is None else to_run(row)


def to_run(row: sqlite3.Row) -> dict[str, Any]:
    """API 응답 Run. trades는 저장값 그대로, 순번 = 배열 인덱스 (D39). equity·시세 지문은 넣지 않는다."""
    inputs = json.loads(row["inputs"])
    trades = json.loads(row["trades"])
    summary = json.loads(row["summary"])
    stopped = {t["code"]: t["date"] for t in trades if t["action"] == "stop"}
    s = inputs["strategy"]
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "harness_version": row["harness_version"],
        "market": inputs["market"],
        "period": inputs["period"],
        "evaluated_on": json.loads(row["equity"])[-1][0],  # 실제 마지막 거래일 (기간 끝 평가일)
        "capital_krw": inputs["capital_krw"],
        "strategy": {k: s[k] for k in ("max_positions", "position_size_pct", "stop_loss_pct", "entry", "pick")},
        "symbols": [
            {"code": sym["code"], "name": sym["name"], "stopped_on": stopped.get(sym["code"])}
            for sym in inputs["symbols"]
        ],
        "summary": {k: summary[k] for k in ("final_krw", "pnl_krw", "pnl_pct")},
        "price_source": inputs["prices"]["source"],
        "trades": trades,
    }
