"""실행 1회 조립 (D28·D32): 하네스 읽기 → 조건·종목 → 시세 → 엔진 → 평가 → INSERT.

실행 1번 = 구간(해) 5개 (L1e4, D147~D154): 해마다 runs 1행, 묶음 = inputs.batch. 전부 메모리에서 계산한 뒤
한 트랜잭션에 INSERT (D151). 예외가 나면 INSERT 없음. 시세 캐시는 prices.py 규칙으로 종목마다 write-once.
엔진 v2(L1d): 조건 = guardrails.conditions() 한 묶음, 시가·종가 bars + 미국은 환율 시리즈 (D137~D144).
옛 v1 실행 행은 고치지 않고 그대로 읽는다 (D8·D28).
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import uuid
from datetime import date, timedelta
from typing import Any

from . import backtest, guardrails
from .db import utc_now
from .guardrails import evaluate
from .prices import PriceError, PriceSource, fingerprint

log = logging.getLogger(__name__)

FX_LEAD_DAYS = 14  # 환율은 구간 시작 14일 전부터 받는다 (첫 체결일 전 값 확보, D140)


class NoAgent(Exception):
    """하네스 버전이 없음 (진단 전)."""


def prices_hash(prices: dict[str, list[tuple]]) -> str:
    """시세 지문. 봉 칸 수와 무관(v1 [날짜, 종가] = 예전과 같은 JSON, v2 [날짜, 시가, 종가])."""
    blob = json.dumps(
        {c: [list(b) for b in bars] for c, bars in prices.items()},
        sort_keys=True,
        separators=(",", ":"),
    )
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class ConditionsChanged(Exception):
    """검증 실행의 계산 조건이 근거 실행과 다름 (D53). INSERT 없음."""


def _conditions(strategy: backtest.Strategy, source: PriceSource, window_id: str) -> dict[str, Any]:
    """시세를 받기 전에 정해지는 계산 조건 = guardrails.conditions(그 구간) + 그해 종목 후보에서 고른 종목 (L1e4)."""
    cond = guardrails.conditions(strategy.market, window_id, engine_version=backtest.ENGINE_VERSION,
                                 price_source=source.name)
    if (cond["fill"], cond["quantity"]) != (backtest.FILL, backtest.QUANTITY):
        raise RuntimeError(f"가드레일 체결 규칙 {cond['fill']}/{cond['quantity']} ≠ 엔진 "
                           f"{backtest.FILL}/{backtest.QUANTITY}")
    win = cond["window"]
    return {
        **cond,
        "period": {"start": win["start"], "end": win["end"]},
        "symbols": backtest.pick_symbols(strategy, guardrails.universe(strategy.market, window_id)["symbols"]),
    }


def current_key(market: str, window_id: str, price_source: str) -> str:
    """그 구간의 지금 계산 조건 conditions_key (시세 없이, guardrails 읽기만). 엔진 버전·구간·금액·종목 기준일·
    시세 출처·환율 시리즈·체결 규칙·비용 표 지문이 모두 들어 있다 (KEY_FIELDS, L1e3). 키는 해마다 다르다 (D148)."""
    return guardrails.conditions(market, window_id, engine_version=backtest.ENGINE_VERSION,
                                 price_source=price_source)["conditions_key"]


def same_conditions(inputs: dict[str, Any], price_source: str) -> bool:
    """그 실행의 저장 조건 = 그 행 구간(inputs.window.id)의 지금 조건인가 (D148). 키 없는 실행(v1 등)·
    구간 없음·guardrails에 없는 구간 = 다름."""
    key = inputs.get("conditions_key")
    window = inputs.get("window")
    if key is None or not window:
        return False
    try:
        return key == current_key(inputs["market"], window["id"], price_source)
    except guardrails.GuardrailsError:
        return False


def _compute(strategy: backtest.Strategy, c: dict[str, Any], source: PriceSource) -> tuple[dict, dict, dict]:
    """시세 → 엔진 → 평가 → (inputs, out, summary). PriceError."""
    symbols = c["symbols"]
    codes = [s["code"] for s in symbols]
    start, end = c["period"]["start"], c["period"]["end"]
    bars = source.bars(strategy.market, codes, start, end)
    fx = None
    if strategy.market == "us":
        fx_start = (date.fromisoformat(start) - timedelta(days=FX_LEAD_DAYS)).isoformat()
        fx = source.fx(c["fx_source"], fx_start, end)
    try:
        out = backtest.run(strategy, bars, codes, c["capital_krw"], c["costs_table"], fx)
    except (backtest.NoTradingDays, backtest.NoFxRate) as e:  # 시세·환율 문제 → 시세 실패와 같이 다룬다
        raise PriceError(str(e)) from None
    days = [d for d, _ in out["equity"]]
    if days[0] != c["universe_as_of"]:  # 첫 거래일 ≠ 종목 기준일이면 조용히 밀리지 않게 (D137)
        raise PriceError(f"첫 거래일 {days[0]} ≠ 종목 기준일 {c['universe_as_of']}")
    summ = evaluate.summary(out["equity"], c["capital_krw"], out["trades"])
    fx_inputs = None
    if fx is not None:
        first, last = backtest.fx_on(fx, days[1]), backtest.fx_on(fx, days[-1])
        fx_inputs = {
            "source": source.name,
            "series": c["fx_source"],
            "hash": fingerprint(fx),
            "rule": "last_before_day",
            "first": [first[0], float(first[1])],
            "last": [last[0], float(last[1])],
        }
    inputs = {
        "engine_version": c["engine_version"],
        "period": c["period"],
        "window": c["window"],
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
        "fill": c["fill"],
        "quantity": c["quantity"],
        "prices": {"source": source.name, "fields": ["open", "close"], "hash": prices_hash(bars)},
        "fx": fx_inputs,
        # excluded = 계산에 넣지 않은 것 (L1e1부터 기록. 그 전 v2 실행엔 없음, 고치지 않는다)
        "costs": {"table": c["costs_table"], "hash": c["costs_hash"], "excluded": c["costs_excluded"]},
        "conditions_key": c["conditions_key"],
    }
    return inputs, out, summ


def _insert_backtest(conn: sqlite3.Connection, user_id: int, harness_version_id: int, inputs: dict, out: dict,
                     summ: dict, created_at: str) -> int:
    cur = conn.execute(
        """
        INSERT INTO runs (user_id, harness_version_id, kind, inputs, trades, equity, summary, created_at)
        VALUES (?, ?, 'backtest', ?, ?, ?, ?, ?)
        """,
        (user_id, harness_version_id, _dumps(inputs), _dumps(out["trades"]), _dumps(out["equity"]),
         _dumps(summ), created_at),
    )
    return cur.lastrowid


def execute(conn: sqlite3.Connection, user_id: int, source: PriceSource) -> dict[str, Any]:
    """구간(해)마다 새로 계산 → 한 트랜잭션에 해마다 1행 INSERT (구간 순, 같은 inputs.batch, D147·D151).
    반환 = 마지막 구간 행의 Run(same_conditions·years 포함). 한 해라도 실패하면 INSERT 0.
    NoAgent / StrategyError / PriceError(CacheMismatch·첫 거래일 불일치 포함)."""
    hv = conn.execute(
        "SELECT id, files FROM harness_versions WHERE user_id = ? ORDER BY version DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    if hv is None:
        raise NoAgent()
    strategy = backtest.parse_strategy(json.loads(hv["files"])["strategy.yaml"])
    conds = [_conditions(strategy, source, w["id"]) for w in guardrails.windows()]  # 외부 호출 0
    results = []
    for c in conds:  # 전부 메모리에서. 실패한 해는 서버 로그에만 (화면 문구 그대로, D151)
        try:
            results.append(_compute(strategy, c, source))
        except PriceError as e:
            log.warning("run failed at window %s (%s): %s", c["window"]["id"], type(e).__name__, e)
            raise
    batch = uuid.uuid4().hex  # 계산 입력 아님, conditions_key 밖 (D147)
    created_at = utc_now()
    with conn:
        for inputs, out, summ in results:
            last_id = _insert_backtest(conn, user_id, hv["id"], {**inputs, "batch": batch}, out, summ, created_at)
    return _get(conn, "r.id = ?", (last_id,), source.name)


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

    근거 행과 같은 구간 1개만 계산한다 (D150). 근거에 구간이 없거나(v1) guardrails에 없는 구간이거나, 시장·
    conditions_key가 다르면(근거에 키가 없으면 = 다름) 시세를 받기 전에 ConditionsChanged (INSERT 없음).
    엔진 버전·기간·금액·종목 기준일·시세 출처는 키 안에 있다 (D53 → L1e3).
    StrategyError / PriceError / sqlite3.IntegrityError(제안당 1번, runs_one_validation).
    """
    strategy = backtest.parse_strategy(files["strategy.yaml"])
    window = evidence_inputs.get("window")
    if not window:
        raise ConditionsChanged("window")
    try:
        c = _conditions(strategy, source, window["id"])
    except guardrails.GuardrailsError:
        raise ConditionsChanged("window") from None
    if strategy.market != evidence_inputs["market"]:
        raise ConditionsChanged("market")
    if c["conditions_key"] != evidence_inputs.get("conditions_key"):
        raise ConditionsChanged("conditions_key")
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


def latest(conn: sqlite3.Connection, user_id: int, price_source: str | None = None) -> dict[str, Any] | None:
    """사용자의 가장 최근 모의매매 실행 → Run, 없으면 None. 검증 실행은 안 본다 (D53).
    price_source(지금 시세 출처 이름)를 주면 Run에 same_conditions가 붙는다 (L1e3)."""
    return _get(conn, "r.user_id = ? AND r.kind = 'backtest' ORDER BY r.id DESC LIMIT 1", (user_id,), price_source)


def by_id(conn: sqlite3.Connection, user_id: int, run_id: int, price_source: str | None = None) -> dict[str, Any] | None:
    """그 사용자의 그 모의매매 실행 → Run. 없거나 남의 것이거나 검증 실행이면 None (D39·D53). price_source는 latest와 같다."""
    return _get(conn, "r.id = ? AND r.user_id = ? AND r.kind = 'backtest'", (run_id, user_id), price_source)


def equity_of(conn: sqlite3.Connection, user_id: int, run_id: int) -> list[list[Any]] | None:
    """그 사용자의 그 모의매매 실행의 날마다 자산 [[date, krw], ...] 저장값 그대로 (S8 홈 그래프).
    없거나 남의 것이거나 검증 실행이면 None. Run 응답은 넓히지 않는다."""
    row = conn.execute(
        "SELECT equity FROM runs WHERE id = ? AND user_id = ? AND kind = 'backtest'", (run_id, user_id)
    ).fetchone()
    return None if row is None else json.loads(row["equity"])


def _get(conn: sqlite3.Connection, where: str, params: tuple, price_source: str | None = None) -> dict[str, Any] | None:
    row = conn.execute(
        f"""
        SELECT r.id, r.user_id, r.inputs, r.trades, r.equity, r.summary, r.created_at, h.version AS harness_version
        FROM runs r JOIN harness_versions h ON h.id = r.harness_version_id
        WHERE {where}
        """,
        params,
    ).fetchone()
    if row is None:
        return None
    run = to_run(row, price_source)
    run["years"] = _years(conn, row["user_id"], json.loads(row["inputs"]))
    return run


def _years(conn: sqlite3.Connection, user_id: int, inputs: dict[str, Any]) -> list[dict[str, Any]] | None:
    """같은 묶음(inputs.batch)의 해마다 결과, 구간 순 (D154). batch 없는 옛 행(v1, L1d~L1e3) = None.
    합계·평균은 만들지 않는다."""
    batch = inputs.get("batch")
    if batch is None:
        return None
    rows = conn.execute(
        """
        SELECT id, inputs, summary FROM runs
        WHERE user_id = ? AND kind = 'backtest' AND json_extract(inputs, '$.batch') = ?
        ORDER BY id
        """,
        (user_id, batch),
    ).fetchall()
    years = []
    for r in rows:
        summ = json.loads(r["summary"])
        years.append({
            "run_id": r["id"],
            "window": json.loads(r["inputs"])["window"]["id"],
            "final_krw": summ["final_krw"],
            "pnl_krw": summ["pnl_krw"],
            "pnl_pct": summ["pnl_pct"],
            "costs_total_krw": summ["costs_krw"]["total"],
        })
    return years


def _fx_of(fx: dict[str, Any] | None) -> dict[str, Any] | None:
    """inputs.fx → 화면에 필요한 것만: 출처·시리즈(문장 고르기용)와 시작·끝 환율 [날짜, 값]."""
    if not fx:
        return None
    return {k: fx[k] for k in ("source", "series", "first", "last")}


def to_run(row: sqlite3.Row, price_source: str | None = None) -> dict[str, Any]:
    """API 응답 Run. trades는 저장값 그대로, 순번 = 배열 인덱스 (D39). equity·시세 지문·conditions_key는 넣지 않는다.
    price_source를 주면 same_conditions(지금 조건과 같은지, 불리언 하나)를 붙인다 (L1e3)."""
    inputs = json.loads(row["inputs"])
    trades = json.loads(row["trades"])
    summary = json.loads(row["summary"])
    stopped = {t["code"]: t["date"] for t in trades if t["action"] == "stop"}
    s = inputs["strategy"]
    equity = json.loads(row["equity"])
    run = {
        "id": row["id"],
        "created_at": row["created_at"],
        "harness_version": row["harness_version"],
        "engine_version": inputs["engine_version"],  # 화면이 문구를 고르는 기준 (D144). v1 행 = 1
        "market": inputs["market"],
        "period": inputs["period"],
        "evaluated_on": equity[-1][0],  # 실제 마지막 거래일 (기간 끝 평가일)
        # 실제 첫 거래일. period.start는 구간 시작이라 휴장일일 수 있다(미국 2023-01-02) (L1e4b)
        "first_day": equity[0][0],
        # 종목을 고른 기준일 (실행 당시 저장값). v2는 첫 거래일과 같다 (D137)
        "universe_as_of": inputs.get("universe_as_of"),
        "capital_krw": inputs["capital_krw"],
        "strategy": {k: s[k] for k in ("max_positions", "position_size_pct", "stop_loss_pct", "entry", "pick")},
        "symbols": [
            {"code": sym["code"], "name": sym["name"], "stopped_on": stopped.get(sym["code"])}
            for sym in inputs["symbols"]
        ],
        # v2(평가기 2): 비용 전 금액·비용 항목도 저장값 그대로. 화면은 다시 계산하지 않는다 (L1e1)
        "summary": {k: summary[k] for k in ("final_krw", "pnl_krw", "pnl_pct", "gross_final_krw", "costs_krw")
                    if k in summary},
        # 계산 조건 (v2만, 그 실행 당시 값). 국내·v1 = None. 시세 지문은 넣지 않는다
        "fx": _fx_of(inputs.get("fx")),
        "costs_excluded": (inputs.get("costs") or {}).get("excluded"),
        "price_source": inputs["prices"]["source"],
        "trades": trades,
    }
    if price_source is not None:
        run["same_conditions"] = same_conditions(inputs, price_source)
    return run
