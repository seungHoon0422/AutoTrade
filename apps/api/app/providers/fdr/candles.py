"""FDR 일봉 받기 (옛 prices.FdrQuotes의 받는 부분, D71·D79·D106). 표시용만 — 백테스트는 prices.FdrPrices(D27) 그대로.

FinanceDataReader `Open High Low Close Volume`. `Adj Close`·`Change`는 안 쓴다(D26). 캐시·마감 규칙은 cache.py.
미국 지수 3개·환율 봉은 토스에 없어 늘 여기서 받는다(D106).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable

from ..base import NotFound, Ohlcv, Ref, Unavailable, dec
from ..cache import local_today

# 외부에서 받은 그대로의 한 줄: 날짜, 시, 고, 저, 종, 거래량 (없는 값 None)
RawRow = tuple[str, "float | None", "float | None", "float | None", float, "float | None"]

# 지수·환율: 우리 코드 → FDR 심볼. 이 표 밖은 부르지 않는다 (D76)
INDEX_SYMBOL: dict[tuple[str, str], str] = {
    ("kr_index", "KS11"): "KS11",
    ("kr_index", "KQ11"): "KQ11",
    ("us_index", "US500"): "US500",
    ("us_index", "IXIC"): "IXIC",
    ("us_index", "DJI"): "DJI",
    ("fx", "USDKRW"): "USD/KRW",
}


def fdr_daily(symbol: str, start: str, end: str) -> list[RawRow]:
    """FinanceDataReader 일봉 start~end, 반올림 전 값. 모든 실패는 Unavailable."""
    try:
        import FinanceDataReader as fdr  # 지연 import: 앱 시작·테스트에서 pandas를 안 불러옴 (D35)

        until = (date.fromisoformat(end) + timedelta(days=1)).isoformat()  # 미국 소스는 end 그날을 뺀다
        df = fdr.DataReader(symbol, start, until)
        cols = list(getattr(df, "columns", []))
        if df is None or "Close" not in cols:
            raise Unavailable(f"{symbol}: no Close")

        def col(name: str) -> list[float | None]:
            return [float(x) for x in df[name]] if name in cols else [None] * len(df)

        rows = zip(df.index, col("Open"), col("High"), col("Low"), col("Close"), col("Volume"))
        out: list[RawRow] = []
        for ts, o, h, l, c, v in rows:
            day = ts.strftime("%Y-%m-%d")
            if day < start or day > end or c is None or c != c:  # 앞 하루 섞임(야후 시간대)·NaN 자르기
                continue
            out.append((day, o, h, l, c, v))
    except Unavailable:
        raise
    except Exception as e:  # 네트워크·파싱 등
        raise Unavailable(f"{symbol}: {type(e).__name__}") from None
    return out


def _bar(row: RawRow) -> Ohlcv:
    """시·고·저가 없거나 NaN·0 이하면 종가로(D80 보정과 같은 결과). 거래량 NaN → None."""
    day, o, h, l, c, v = row
    close = dec(c)
    if close is None:
        raise Unavailable("close")
    ohl = []
    for x in (o, h, l):
        d = dec(x)
        ohl.append(close if d is None or d <= 0 else d)
    vd = dec(v)
    vol = None if vd is None else int(vd.quantize(Decimal(1), ROUND_HALF_UP))
    return Ohlcv(date.fromisoformat(day), ohl[0], ohl[1], ohl[2], close, vol)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class FdrDaily:
    """DailyFeed: kr·us(목록 확인 코드) + 지수·환율(고정 표)."""

    def __init__(self, fetch: Callable[[str, str, str], list[RawRow]] = fdr_daily,
                 now: Callable[[], datetime] = _now_utc) -> None:
        self.fetch = fetch
        self.now = now

    def daily(self, ref: Ref, since: date) -> list[Ohlcv]:
        if ref.scope in ("kr", "us"):
            symbol = ref.code
        else:
            symbol = INDEX_SYMBOL.get((ref.scope, ref.code))  # type: ignore[assignment]
            if symbol is None:
                raise NotFound(ref.code)
        end = local_today(ref.scope, self.now())
        return [_bar(r) for r in self.fetch(symbol, since.isoformat(), end.isoformat())]
