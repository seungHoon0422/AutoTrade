"""방향 B 추세 따라가기 지표·신호 (D159, docs/steps/L2.arch.md 2절). 순수 함수 — 표준 라이브러리만 import.

입력은 한 종목 자기 봉을 판단일 d까지 자른 목록(마지막 원소 = d). d 뒤 봉은 받지 않는다(미래 정보 없음, D158).
지표는 전부 종가 기준(D157). 값은 Decimal(repr(float)), 비교는 나눗셈 없이 곱해서 한다.
엔진(L2c)과 나중의 실시간 섀도(C1)가 같은 함수를 쓴다.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal

# 엔진 고정 값 (하네스 값 아님, D162). 준비 기간 길이를 정한다
MA_SHORT = 150
MA_LONG = 200
RISING_DAYS = 20  # 200일선 "상승 중" = 20거래일 전 200일선보다 큼
YEAR_BARS = 252  # 52주 고저 창, 매수 신호에 필요한 최소 봉 수 (d 포함)

PARAM_KEYS = ("lookback_days", "volume_pct", "close_above_pct", "high_near_pct", "low_above_pct", "exit_ma_days")


def _dec(value: int | float) -> Decimal:
    return Decimal(repr(value))


def _sum(values: Sequence[float]) -> Decimal:
    return sum((_dec(v) for v in values), Decimal(0))


def ma(closes: Sequence[float], n: int) -> Decimal | None:
    """마지막 n개 종가 평균 (오늘 포함). 봉 < n이면 None. 기록용 값 — 비교는 합으로 한다."""
    if n < 1 or len(closes) < n:
        return None
    return _sum(closes[-n:]) / n


def _ma_sum(closes: Sequence[float], n: int, back: int = 0) -> Decimal | None:
    """끝에서 back개 앞 날까지의 n개 종가 합. 모자라면 None."""
    end = len(closes) - back
    if n < 1 or end < n:
        return None
    return _sum(closes[end - n:end])


def trend_template(closes: Sequence[float], high_near_pct: int, low_above_pct: int) -> bool:
    """c > ma150, c > ma200, ma150 > ma200, ma200(d) > ma200(d−20), c ≥ low52 × (100+low)/100,
    c ≥ high52 × (100−high)/100. 52주 = 오늘 포함 252개 종가. 봉 < 252면 거짓."""
    if len(closes) < YEAR_BARS:
        return False
    c = _dec(closes[-1])
    s150, s200 = _ma_sum(closes, MA_SHORT), _ma_sum(closes, MA_LONG)
    s200_prev = _ma_sum(closes, MA_LONG, RISING_DAYS)
    year = [_dec(v) for v in closes[-YEAR_BARS:]]
    high, low = max(year), min(year)
    return (
        c * MA_SHORT > s150
        and c * MA_LONG > s200
        and s150 * MA_LONG > s200 * MA_SHORT
        and s200 > s200_prev
        and c * 100 >= low * (100 + low_above_pct)
        and c * 100 >= high * (100 - high_near_pct)
    )


def breakout_line(closes: Sequence[float], lookback_days: int) -> Decimal | None:
    """돌파선 = 전날까지 L개 종가 최고 (오늘 뺌). 봉 < L+1이면 None."""
    if lookback_days < 1 or len(closes) < lookback_days + 1:
        return None
    return max(_dec(v) for v in closes[-lookback_days - 1:-1])


def breakout_close(closes: Sequence[float], lookback_days: int, close_above_pct: int) -> bool:
    """돌파 + 안착: c × 100 ≥ 돌파선 × (100 + p)."""
    line = breakout_line(closes, lookback_days)
    if line is None:
        return False
    return _dec(closes[-1]) * 100 >= line * (100 + close_above_pct)


def volume_surge(volumes: Sequence[int | None], lookback_days: int, volume_pct: int) -> bool:
    """v × 100 × L ≥ (전날까지 L일 거래량 합) × p. 평균 창은 오늘 뺌. 오늘·창에 None 있거나 봉 < L+1이면 거짓."""
    if lookback_days < 1 or len(volumes) < lookback_days + 1:
        return False
    today, window = volumes[-1], volumes[-lookback_days - 1:-1]
    if today is None or any(v is None for v in window):
        return False
    return Decimal(today) * 100 * lookback_days >= Decimal(sum(window)) * volume_pct


def buy_check(
    closes: Sequence[float], volumes: Sequence[int | None], params: Mapping[str, int]
) -> tuple[bool, dict | None]:
    """매수 신호 = 추세 템플릿 ∧ 돌파 + 안착 ∧ 거래량. 봉 < 252면 (False, None).

    둘째 값 = 그날 본 근거 값 {close, line, volume, volume_avg, ma150, ma200, ma200_prev, high_52w, low_52w}
    (L2c가 매수 행 reason.signal에 그대로 넣는다, 절대 규칙 4). 평균 값은 기록용(나눗셈)이고 판단은 곱셈 비교.
    """
    if len(closes) != len(volumes):
        raise ValueError("closes·volumes 길이가 다름")
    if len(closes) < YEAR_BARS:
        return False, None
    lookback = params["lookback_days"]
    ok = (
        trend_template(closes, params["high_near_pct"], params["low_above_pct"])
        and breakout_close(closes, lookback, params["close_above_pct"])
        and volume_surge(volumes, lookback, params["volume_pct"])
    )
    line = breakout_line(closes, lookback)
    window = volumes[-lookback - 1:-1]
    volume_avg = None if any(v is None for v in window) else Decimal(sum(window)) / lookback
    s200_prev = _ma_sum(closes, MA_LONG, RISING_DAYS)
    year = closes[-YEAR_BARS:]
    evidence = {
        "close": closes[-1],
        "line": None if line is None else float(line),
        "volume": volumes[-1],
        "volume_avg": None if volume_avg is None else float(volume_avg),
        "ma150": float(ma(closes, MA_SHORT)),
        "ma200": float(ma(closes, MA_LONG)),
        "ma200_prev": float(s200_prev / MA_LONG),
        "high_52w": max(year),
        "low_52w": min(year),
    }
    return ok, evidence


def buy_signal(closes: Sequence[float], volumes: Sequence[int | None], params: Mapping[str, int]) -> bool:
    return buy_check(closes, volumes, params)[0]


def trend_exit(closes: Sequence[float], exit_ma_days: int) -> bool:
    """추세 매도: c × n < (오늘 포함 n개 종가 합) = 종가 < n일선. 봉 < n이면 거짓."""
    s = _ma_sum(closes, exit_ma_days)
    if s is None:
        return False
    return _dec(closes[-1]) * exit_ma_days < s
