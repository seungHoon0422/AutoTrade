"""종목 화면 숫자 (S9a, D73·D81·D82). 순수 함수만: IO 없음, 판단에 안 들어간다 (D72·D90).

입력은 공급자 일봉(providers.base.Ohlcv, Decimal). 응답 직전 반올림·보정은 candles() 한 곳(D80·D108).
그 뒤로는 반올림 끝난 Candle로 묶기·고르기·차이 계산만 한다.
- 봉 묶기: 주 = ISO 주(월~일), 월 = 달력 월. 시 = 첫날, 고 = 최대, 저 = 최소, 종 = 끝날, 거래량 = 합, 날짜 = 첫 거래일
- 기간·52주 통계는 봉 단위와 무관하게 일봉에서. 최고·최저는 고가·저가 기준, 같으면 이른 날짜
"""
from __future__ import annotations

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from .providers.base import Ohlcv

# 일봉 한 개(응답용, 반올림 끝): 날짜, 시가, 고가, 저가, 종가, 거래량(없으면 None). 날짜 오름차순
Candle = tuple[str, "int | float", "int | float", "int | float", "int | float", "int | None"]

Interval = Literal["d", "w", "m"]
Range = Literal["1m", "3m", "6m", "1y", "3y", "5y"]
RANGE_MONTHS: dict[str, int] = {"1m": 1, "3m": 3, "6m": 6, "1y": 12, "3y": 36, "5y": 60}
# 봉 단위마다 고를 수 있는 기간. 밖이면 422 (D82)
ALLOWED: dict[str, set[str]] = {
    "d": set(RANGE_MONTHS),
    "w": {"3m", "6m", "1y", "3y", "5y"},
    "m": {"1y", "3y", "5y"},
}
DAYS_ROWS = 20  # 일별 시세 표 줄 수


def round_price(decimals: int, value: float | int | str | Decimal) -> int | float:
    """응답 직전 한 번 반올림 (D73·D80·D108): 자릿수는 종목 종류(국내 주식 0, 그 밖 2). ROUND_HALF_UP."""
    q = Decimal(1).scaleb(-decimals)
    d = Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP)
    return int(d) if decimals == 0 else float(d)


def candles(bars: list[Ohlcv], decimals: int) -> list[Candle]:
    """공급자 일봉 → 응답 Candle (D80): 반올림, 시·고·저가 0 이하면 종가로, 고 = max, 저 = min.
    거래량이 전 기간 없거나 0이면 전부 None."""
    no_volume = all(not b.volume for b in bars)
    out: list[Candle] = []
    for b in bars:
        close = round_price(decimals, b.close)
        ohl = [close if x <= 0 else round_price(decimals, x) for x in (b.open, b.high, b.low)]
        allv = [*ohl, close]
        out.append((b.t.isoformat(), ohl[0], max(allv), min(allv), close, None if no_volume else b.volume))
    return out


def allowed(rng: str, interval: str) -> bool:
    """1d(분봉, S11d)는 봉 단위와 상관없이 허용(봉 버튼은 흐림, 서버는 interval을 안 씀)."""
    return rng == "1d" or rng in ALLOWED.get(interval, set())


def _num(decimals: int, value: Decimal) -> int | float:
    if decimals == 0:
        return int(value)
    return float(value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP))


def diff(decimals: int, frm: int | float, to: int | float) -> tuple[int | float, float]:
    """(to − from, 그 %, 소수 2자리). 저장된 값에서 계산 (D73)."""
    a, b = Decimal(str(frm)), Decimal(str(to))
    change = b - a
    pct = (change / a * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return _num(decimals, change), float(pct)


def range_start(last_day: str, months: int) -> str:
    """마지막 봉 날짜에서 달력으로 months개월 전. 말일이 넘치면 그 달 말일 (D73)."""
    d = date.fromisoformat(last_day)
    total = d.year * 12 + (d.month - 1) - months
    y, m = divmod(total, 12)
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1])).isoformat()


def _bucket(day: str, interval: str) -> tuple[int, int]:
    d = date.fromisoformat(day)
    if interval == "w":
        iso = d.isocalendar()
        return iso[0], iso[1]
    return d.year, d.month


def group(daily: list[Candle], interval: str) -> list[Candle]:
    """일봉 → 주·월봉. 진행 중인 마지막 묶음도 그대로. 일봉이면 그대로."""
    if interval == "d":
        return list(daily)
    out: list[Candle] = []
    key: tuple[int, int] | None = None
    for bar in daily:
        k = _bucket(bar[0], interval)
        if k != key:
            out.append(bar)
            key = k
            continue
        d0, o, h, l, _, v = out[-1]
        vol = v if bar[5] is None else (bar[5] if v is None else v + bar[5])
        out[-1] = (d0, o, max(h, bar[2]), min(l, bar[3]), bar[4], vol)
    return out


def _extremes(bars: list[Candle]) -> tuple[Candle, Candle]:
    """고가 최대 봉, 저가 최소 봉. 같은 값이면 이른 날짜."""
    high = low = bars[0]
    for b in bars[1:]:
        if b[2] > high[2]:
            high = b
        if b[3] < low[3]:
            low = b
    return high, low


def _close(bar: Candle) -> dict[str, Any]:
    return {"date": bar[0], "close": bar[4]}


def _ohlcv(bar: Candle) -> dict[str, Any]:
    return {"date": bar[0], "open": bar[1], "high": bar[2], "low": bar[3], "close": bar[4], "volume": bar[5]}


def w52(daily: list[Candle]) -> dict[str, Any]:
    """52주 최고·최저 (D81): 마지막 봉에서 12개월, 고가·저가 기준, 같으면 이른 날짜. 상세 머리·미리보기가 같이 쓴다(D123)."""
    last = daily[-1]
    high, low = _extremes([b for b in daily if b[0] >= range_start(last[0], 12)])
    return {"high": {"date": high[0], "price": high[2]}, "low": {"date": low[0], "price": low[3]}}


def view(decimals: int, daily: list[Candle], rng: str, interval: str) -> dict[str, Any]:
    """종목·지수 화면의 숫자 부분. daily는 오름차순 일봉 1개 이상(candles()를 거친 값)."""
    dec = decimals
    last = daily[-1]
    prev = daily[-2] if len(daily) > 1 else None
    change, pct = diff(dec, prev[4], last[4]) if prev else (None, None)

    start = range_start(last[0], RANGE_MONTHS[rng])
    period = [b for b in daily if b[0] >= start]
    p_high, p_low = _extremes(period)
    p_change, p_pct = diff(dec, period[0][4], period[-1][4])
    bars = group(daily, interval)
    frm = next(i for i, b in enumerate(bars) if b[0] >= start) if bars[-1][0] >= start else len(bars) - 1

    days = []
    tail = daily[-(DAYS_ROWS + 1):]
    for i in range(len(tail) - 1, max(len(tail) - 1 - DAYS_ROWS, -1), -1):
        bar = tail[i]
        before = tail[i - 1] if i > 0 else None
        d_change, d_pct = diff(dec, before[4], bar[4]) if before else (None, None)
        days.append({**_ohlcv(bar), "change": d_change, "change_pct": d_pct})

    return {
        "decimals": dec,
        "last": _ohlcv(last),
        "prev": _close(prev) if prev else None,
        "change": change,
        "change_pct": pct,
        "w52": w52(daily),
        "chart": {
            "range": rng,
            "interval": interval,
            "bars": [list(b) for b in bars],
            "from": frm,
            "first": _close(period[0]),
            "last": _close(period[-1]),
            "high": {"date": p_high[0], "price": p_high[2]},
            "low": {"date": p_low[0], "price": p_low[3]},
            "change": p_change,
            "change_pct": p_pct,
            # 묶음(일·주·월 끝 봉)에 들어간 마지막 일봉 (D122 chart.today. 분봉 today 불리언과 겹쳐 이름 today_bar): 프론트 mergeLive가 지금 값으로 끝 묶음을 고칠 때 뺄 몫
            "today_bar": list(last),
        },
        "days": days,
    }


def minute_view(decimals: int, bars: list[Candle]) -> dict[str, Any]:
    """1일 차트(분봉, S11d): 봉 날짜 자리 = 봉 끝 시각 ISO(한국 시각). 기간 = 그날 전체.
    처음 막대 종가 대비 등락, 최고·최저 = 분봉 고가·저가(같으면 이른 시각). bars는 1개 이상(candles()를 거친 값)."""
    high, low = _extremes(bars)
    change, pct = diff(decimals, bars[0][4], bars[-1][4])
    return {
        "range": "1d",
        "interval": "min",
        "bars": [list(b) for b in bars],
        "from": 0,
        "first": _close(bars[0]),
        "last": _close(bars[-1]),
        "high": {"date": high[0], "price": high[2]},
        "low": {"date": low[0], "price": low[3]},
        "change": change,
        "change_pct": pct,
    }
