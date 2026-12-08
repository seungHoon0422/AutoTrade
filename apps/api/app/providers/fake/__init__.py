"""가짜 공급자 (D74·D88·D99). apps/api/fixtures/fake_stocks.json 하나로 모든 기능. **실제 값 아님.** 파일 캐시·네트워크 없음.

- 일봉 공식(D88): 종가 c_i = base + step × |((i+phase) mod 40) − 20|, 시가 = c_(i−1)(첫날 c_0),
  고가·저가 = max·min(시, 종) ± step, 거래량 = volume × (1 + ((i+phase) mod 5)) (volume 없으면 None).
  날짜 = 끝 날짜에서 거꾸로 평일 1320개(휴일 없음). "quote"가 없는 종목 = 시세 실패 경로.
- 순위(D99): "board"의 kr 행에서 정렬을 계산한다. "us"가 없음 = unavailable 경로.
- 현재가 = board의 last(있으면), 아니면 마지막 종가. 기준 시각 = board의 as_of_{시장}(없으면 as_of, 미국은 null = 시각 없음).
  분봉·투자자 동향·장 운영·가격제한·환율도 공식으로 만든 가짜.
- 종목 정보(S11b): 픽스처 name_en·kind·leverage·listed_on·notices·suspended(없으면 null·일반 주식).
- 환율 rate(at): at의 한국 날짜 이하 마지막 봉 종가, 기준 시각 = 그 날 15:30 KST.
- 미국 투자자 동향·미국 지수 현재가는 기능 자체를 선언하지 않는다 = "지원 안 함" 경로.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo

from ..base import (
    DailyFeed, FlowDay, FxFeed, FxRate, InvestorFlowFeed, LimitsFeed, ListingFeed, Market, MinuteFeed, Notice,
    NotFound, Ohlcv, PriceLimits, Quote, QuoteFeed, Ranking, RankingFeed, RankingRow, Ref, Session, SessionFeed,
    StockBrief, StockInfo, StockInfoFeed, Unavailable, Unsupported, aware,
)
from ..config import API_DIR

FIXTURE_PATH = API_DIR / "fixtures" / "fake_stocks.json"
DAYS = 1320
KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")
CURRENCY = {"kr": "KRW", "us": "USD"}
# 가짜 장 시간 (현지): (상태, 시작, 끝)
HOURS = {
    "kr": (KST, (("pre", time(8, 0), time(9, 0)), ("regular", time(9, 0), time(15, 30)), ("after", time(15, 30), time(20, 0)))),
    "us": (ET, (("pre", time(4, 0), time(9, 30)), ("regular", time(9, 30), time(16, 0)), ("after", time(16, 0), time(20, 0)))),
}


def dates(end: str, days: int = DAYS) -> list[str]:
    """end에서 거꾸로 평일(월~금) days개, 오름차순. 휴일 없음."""
    out: list[str] = []
    day = date.fromisoformat(end)
    while len(out) < days:
        if day.weekday() < 5:
            out.append(day.isoformat())
        day -= timedelta(days=1)
    return out[::-1]


class FakeFeeds:
    def __init__(self, fixture_path: Path | None = None) -> None:
        self.fixture_path = fixture_path or FIXTURE_PATH  # 부를 때 읽음: 테스트가 실패 경로 픽스처로 바꿔 낄 수 있게

    def _data(self) -> dict[str, Any]:
        return json.loads(self.fixture_path.read_text(encoding="utf-8"))

    def end(self) -> date:
        return date.fromisoformat(self._data()["end"])

    def _entry(self, data: dict[str, Any], ref: Ref) -> dict[str, Any] | None:
        if ref.scope in ("kr", "us"):
            return next((s for s in data["stocks"] if s["market"] == ref.scope and s["code"] == ref.code), None)
        return next((s for s in data["indices"] if s["code"] == ref.code), None)

    def _bars(self, data: dict[str, Any], ref: Ref) -> list[Ohlcv]:
        stock = self._entry(data, ref)
        if stock is None or "quote" not in stock:
            raise Unavailable(f"{ref.code}: no fake quote")
        q = stock["quote"]
        base, step, phase = Decimal(str(q["base"])), Decimal(str(q["step"])), int(q["phase"])
        volume = q.get("volume")
        out: list[Ohlcv] = []
        prev: Decimal | None = None
        for i, day in enumerate(dates(stock.get("end", data["end"]))):
            c = base + step * abs((i + phase) % 40 - 20)
            o = c if prev is None else prev
            vol = None if volume is None else int(volume) * (1 + (i + phase) % 5)
            out.append(Ohlcv(date.fromisoformat(day), o, max(o, c) + step, min(o, c) - step, c, vol))
            prev = c
        return out

    # ---- 목록·종목 정보 ----------------------------------------------------------------
    def universe(self, market: Market) -> list[StockBrief]:
        return [StockBrief(Ref(market, s["code"]), s["name"], s.get("kind", "stock"),
                           market != "kr" or s["code"][5] == "0", s["exchange"], s.get("shares"), s.get("name_en"))
                for s in self._data()["stocks"] if s["market"] == market]

    def info(self, refs: Sequence[Ref]) -> dict[Ref, StockInfo]:
        data = self._data()
        out = {}
        for ref in refs:
            s = self._entry(data, ref) if ref.scope in ("kr", "us") else None
            if s is not None:
                lev = s.get("leverage")
                out[ref] = StockInfo(ref, s["name"], s.get("name_en"), s["exchange"], s.get("kind", "stock"),
                                     ref.scope != "kr" or ref.code[5] == "0",
                                     date.fromisoformat(s["listed_on"]) if s.get("listed_on") else None,
                                     s.get("shares"), None if lev is None else Decimal(str(lev)),
                                     bool(s.get("suspended", False)), CURRENCY[ref.scope])  # type: ignore[arg-type]
        return out

    # ---- 시세 -----------------------------------------------------------------------
    def quotes(self, refs: Sequence[Ref]) -> dict[Ref, Quote]:
        data = self._data()
        board = data.get("board", {})
        out = {}
        for ref in refs:
            row = next((r for r in board.get(ref.scope, []) if r["code"] == ref.code), None)
            if row is not None:
                as_of = aware(board.get(f"as_of_{ref.scope}", board.get("as_of")))
                out[ref] = Quote(ref, Decimal(str(row["last"])), as_of, CURRENCY[ref.scope])  # type: ignore[arg-type]
                continue
            try:
                last = self._bars(data, ref)[-1]
            except Unavailable:
                continue  # 부분 결과: 없는 종목은 빠진다
            out[ref] = Quote(ref, last.close, None, CURRENCY.get(ref.scope) if ref.scope != "fx" else "KRW")  # type: ignore[arg-type]
        return out

    def daily(self, ref: Ref, since: date) -> list[Ohlcv]:
        return [b for b in self._bars(self._data(), ref) if b.t >= since]  # type: ignore[operator]

    def minutes(self, ref: Ref, day: date, after: datetime | None = None) -> list[Ohlcv]:
        if ref.scope != "kr":
            raise Unsupported(ref.scope)
        bars = self._bars(self._data(), ref)
        close = next((b.close for b in bars if b.t == day), bars[-1].close)
        step = (bars[-1].high - bars[-1].close) / 10
        start = datetime.combine(day, time(9, 0), KST)
        out = []
        for i in range(390):  # 09:01 ~ 15:30, 봉 끝 시각
            c = close + step * (abs(i % 20 - 10) - 5)
            out.append(Ohlcv((start + timedelta(minutes=i + 1)).astimezone(timezone.utc), c, c + step, c - step, c,
                             1000 * (1 + i % 5)))
        return out if after is None else [b for b in out if b.t > after]  # type: ignore[operator]

    def ranking(self, market: Market, kind: str) -> Ranking:
        data = self._data()
        board = data.get("board", {})
        if market not in board:
            raise Unavailable(f"fake: no board {market}")  # D99 실패 경로
        rows = []
        for r in board[market]:
            last, base = Decimal(str(r["last"])), Decimal(str(r["base"]))
            rows.append(RankingRow(0, Ref(market, r["code"]), last, base, (last - base) / base,
                                   int(r["volume"]), Decimal(str(r["amount"]))))
        if kind == "amount":
            rows.sort(key=lambda x: (-x.amount, x.ref.code))  # type: ignore[operator]
        elif kind == "volume":
            rows.sort(key=lambda x: (-x.volume, x.ref.code))  # type: ignore[operator]
        elif kind == "gainers":
            rows = sorted((x for x in rows if x.change > 0), key=lambda x: (-x.change, x.ref.code))  # type: ignore[operator]
        elif kind == "losers":
            rows = sorted((x for x in rows if x.change < 0), key=lambda x: (x.change, x.ref.code))  # type: ignore[operator]
        else:
            raise Unsupported(kind)
        ranked = [RankingRow(i + 1, x.ref, x.last, x.base, x.change, x.volume, x.amount) for i, x in enumerate(rows)]
        as_of = aware(board.get(f"as_of_{market}", board.get("as_of")))
        return Ranking(as_of, CURRENCY[market], ranked, CURRENCY[market])  # type: ignore[arg-type]

    # ---- 그 밖 (가짜 공식) ---------------------------------------------------------------
    def investor_flow(self, ref: Ref, count: int) -> list[FlowDay]:
        if ref.scope != "kr":
            raise Unsupported(ref.scope)
        bars = self._bars(self._data(), ref)[-count:][::-1]  # 최신 먼저
        out = []
        for i, b in enumerate(bars):
            v = b.volume or 0
            k = i % 7 - 3
            out.append(FlowDay(b.t, None if i == 0 else v * k // 10, -v * k // 20, v * k // 20 - v // 50,
                               None if i == 0 else v // 50, Decimal("0.5"), provisional=i == 0))  # type: ignore[arg-type]
        return out

    def session(self, market: Market, now: datetime) -> Session:
        tz, hours = HOURS[market]
        local = now.astimezone(tz)
        day = local.date()
        if day.weekday() >= 5:
            phase = "holiday"
        elif local.time() < hours[0][1]:
            phase = "before"
        else:
            phase = next((p for p, s, e in hours if s <= local.time() < e), "closed")
        prev = day - timedelta(days=1)
        while prev.weekday() >= 5:
            prev -= timedelta(days=1)
        edges = []
        for offset in range(0, 4):
            d = day + timedelta(days=offset)
            if d.weekday() < 5:
                edges += [datetime.combine(d, t, tz) for _, s, e in hours for t in (s, e)]
        nxt = min((t for t in edges if t > local), default=None)
        return Session(market, day, phase, None if nxt is None else nxt.astimezone(timezone.utc), prev)

    def limits(self, ref: Ref) -> PriceLimits:
        data = self._data()
        last = self._bars(data, ref)[-1].close
        at = aware(data.get("board", {}).get("as_of")) or datetime.now(timezone.utc)
        if ref.scope != "kr":
            return PriceLimits(None, None, at)
        return PriceLimits(last * Decimal("1.3"), last * Decimal("0.7"), at)

    def notices(self, ref: Ref) -> list[Notice]:
        s = self._entry(self._data(), ref)
        if s is None:
            raise NotFound(ref.code)
        return [Notice(n["code"], date.fromisoformat(n["start"]) if n.get("start") else None,
                       date.fromisoformat(n["end"]) if n.get("end") else None) for n in s.get("notices", [])]

    def rate(self, pair: str, at: datetime | None = None) -> FxRate:
        if pair != "USDKRW":
            raise Unsupported(pair)
        data = self._data()
        bars = self._bars(data, Ref("fx", "USDKRW"))
        if at is not None:
            day = at.astimezone(KST).date()
            bars = [b for b in bars if b.t <= day]  # type: ignore[operator]
            if not bars:
                raise NotFound("fx before data")
        last = bars[-1]
        return FxRate(pair, last.close, datetime.combine(last.t, time(15, 30), KST).astimezone(timezone.utc))  # type: ignore[arg-type]


class FakeProvider:
    name = "fake"
    owner = "fake"

    def __init__(self, fixture_path: Path | None = None) -> None:
        self._feeds = FakeFeeds(fixture_path)

    def connected(self) -> bool:
        return True

    def now(self) -> datetime:
        """가짜 모드 시계 = 픽스처 끝 날짜 저녁(KST). 표시 범위가 실제 오늘에 따라 잘리지 않게."""
        return datetime.combine(self._feeds.end(), time(20, 0), KST).astimezone(timezone.utc)

    def feeds(self) -> Mapping[type, tuple[object, frozenset[str]]]:
        f = self._feeds
        allscopes = frozenset({"kr", "us", "kr_index", "us_index", "fx"})
        kr_us = frozenset({"kr", "us"})
        return {
            ListingFeed: (f, kr_us),
            StockInfoFeed: (f, kr_us),
            QuoteFeed: (f, frozenset({"kr", "us", "kr_index", "fx"})),  # 미국 지수 현재가 없음 (토스와 같게, D106)
            DailyFeed: (f, allscopes),
            MinuteFeed: (f, frozenset({"kr"})),
            RankingFeed: (f, kr_us),  # us = 픽스처에 없음 → unavailable 경로 (D99)
            InvestorFlowFeed: (f, frozenset({"kr"})),  # us = 지원 안 함 경로
            SessionFeed: (f, kr_us),
            LimitsFeed: (f, frozenset({"kr"})),
            FxFeed: (f, frozenset({"fx"})),
        }
