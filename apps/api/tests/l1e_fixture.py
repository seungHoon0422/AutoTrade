"""L1e2 가짜 실행 픽스처 — 실제 값 아님 (가짜 시세 5일, 가짜 환율 fake_fx.json).

가짜 시세 정답(L1d.arch 10절)에는 못 산 종목(skip)이 안 나와서, 엔진 v2를 그대로 돌리되 시세만 아래 표로 바꾼
실행 1건을 runs에 직접 넣는다. 화면 QA·API 테스트용. 한 실행에 다 나온다:
  1위 끝까지 보유 / 2위 갭 손절(판단 종가 45, 체결 시가 44) / 3위 마지막 날 손절 판단만(못 팔았어요)
  4위 예산 < 1주 값(못 샀어요, 예산) / 5위 1주 값 ≤ 예산인데 비용까지 더하면 넘음 / 6위 끝까지 시가 없음(no_open)

QA: cd apps/api && AUTOTRADE_DB=<scratchpad>/l1e.db .venv/bin/python -m tests.l1e_fixture us   (또는 kr)
    → 그 DB 사용자 1의 최근 하네스 버전에 묶인 backtest 행 1개. 실제 DB(data/autotrade.db)에는 쓰지 말 것.
"""
from __future__ import annotations

import json
import sqlite3
import sys

from app import backtest, db, prices, runs

DATES = ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07", "2025-01-08"]

# 종목 순위별 (시가, 종가) 5일. 시장 통화. None = 그날 시초 체결 없음. 가짜
_US = [
    ([100, 100, 95, 91, 110], [100, 95, 91, 110, 120]),   # 보유
    ([50, 50, 48, 44, 40], [50, 48, 45, 40, 60]),         # 01-06 종가 45 판단 → 01-07 시가 44 체결 (갭)
    ([200, 200, 210, 190, 185], [200, 210, 190, 185, 178]),  # 01-08 종가 178 ≤ 180 → 기간 끝, 못 팔았어요
    ([2000] * 5, [2000] * 5),                             # 1주 280만 원 > 예산 150만 원
    ([1071] * 5, [1071] * 5),                             # 1주 149만 9,400 원 ≤ 예산, 비용 더하면 넘음
    ([None] * 5, [100] * 5),                              # 끝까지 시가 없음
]
_KR = [
    ([100, 100, 95, 91, 110], [100, 95, 91, 110, 120]),
    ([50, 50, 48, 44, 40], [50, 48, 45, 40, 60]),
    ([200, 200, 210, 190, 185], [200, 210, 190, 185, 178]),
    ([2_000_000] * 5, [2_000_000] * 5),
    ([1_499_900] * 5, [1_499_900] * 5),                   # 수수료 225 원을 더하면 150만 125 원
    ([None] * 5, [100] * 5),
]
TABLE = {"us": _US, "kr": _KR}
STOP_LOSS_PCT = 10
POSITION_SIZE_PCT = 15  # 예산 150만 원
MAX_POSITIONS = len(_US)


class FixturePrices(prices.FakePrices):
    """위 표를 시세로 주는 가짜 출처. 환율은 FakePrices 그대로 (fake_fx.json). 실제 값 아님."""

    def bars(self, market, codes, start, end):
        rows = TABLE[market]
        return {
            code: [(d, None if o is None else float(o), float(c))
                   for d, o, c in zip(DATES, *rows[i]) if start <= d <= end]
            for i, code in enumerate(codes)
        }


def strategy(market: str) -> backtest.Strategy:
    return backtest.Strategy(market=market, pick="market_cap_top", entry="first_day_equal",
                             max_positions=MAX_POSITIONS, position_size_pct=POSITION_SIZE_PCT,
                             stop_loss_pct=STOP_LOSS_PCT)


def insert(conn: sqlite3.Connection, user_id: int, market: str) -> int:
    """사용자의 최근 하네스 버전에 묶어 backtest 행 1개 INSERT → run id. 전략은 inputs에 남은 위 값(하네스와 다름)."""
    hv = conn.execute("SELECT id FROM harness_versions WHERE user_id = ? ORDER BY version DESC LIMIT 1",
                      (user_id,)).fetchone()
    if hv is None:
        raise SystemExit("하네스 버전이 없어요. 먼저 진단(onboarding)을 하세요.")
    source = FixturePrices()
    strat = strategy(market)
    inputs, out, summ = runs._compute(strat, runs._conditions(strat, source, "2025"), source)
    inputs["_fixture"] = "L1e2 가짜 픽스처 (tests/l1e_fixture.py). 실제 값 아님"
    with conn:
        cur = conn.execute(
            """INSERT INTO runs (user_id, harness_version_id, kind, inputs, trades, equity, summary, created_at)
               VALUES (?, ?, 'backtest', ?, ?, ?, ?, ?)""",
            (user_id, hv["id"], json.dumps(inputs, ensure_ascii=False, sort_keys=True),
             json.dumps(out["trades"], ensure_ascii=False, sort_keys=True),
             json.dumps(out["equity"]), json.dumps(summ, sort_keys=True), db.utc_now()),
        )
    return cur.lastrowid


if __name__ == "__main__":
    conn = db.connect()
    try:
        print(insert(conn, 1, sys.argv[1] if len(sys.argv) > 1 else "us"))
    finally:
        conn.close()
