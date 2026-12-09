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
- 가짜 "장 중"(D127, AUTOTRADE_FAKE_SESSION=open): 시계 = 끝 날 10:00 KST + 만든 뒤 지난 실제 시간, 틱 k = ⌊경과초/15⌋.
  그 시장이 이 시계로 열려 있을 때만(지금은 국내) 현재가 last' = last + step × ((k mod 5) − 2) (last = 표 행 또는 끝 봉 종가),
  표 거래량 + 1000k·거래대금 + 1000k·last·등락률은 last'로, 끝 날 봉 고·저·종·거래량, 분봉(봉 끝 ≤ 지금, 마지막 종가 last').
  **가짜 값.** 백테스트(prices.FakePrices)·data/prices·판단 코드는 이 시계를 모른다.
- 호가·체결(S12e, D127 공식, 가짜): k = 장 중 틱(장 밖 0), last' = 위 현재가. 매도 i=1..5 last' + step·i, 잔량 100i + 10(k mod 3) /
  매수 i=1..5 last' − step·(i−1), 잔량 100i + 10((k+1) mod 3) / 체결 j=0..9 시각 지금 − 3j초, 가격 last' − step·(j mod 2), 수량 10(j+1).
  "지금" = 장 중 시계, 장 밖이면 board 기준 시각(미국은 없음 → 호가 시각 null, 체결은 끝 날 20:00 KST).
- 일별 동향 4종(S12f, 가짜): 일봉 최신 먼저 i번째(v = 거래량, c = 종가). 프로그램은 끝 날부터, 공매도·신용·대차는 전날부터(실제처럼
  다음 날 반영). 프로그램 차익 매수 v/20 · 매도 v/25 + 100i, 비차익 매수 v/5 · 매도 v/4 − 1000i(정수 나눗셈), 순매수 = 매수 − 매도.
  공매도 거래량 v/50, 거래대금 = 거래량 × c, 비중 = 거래량 / v (i = 1이면 null). 신용 융자 신규 v/10 · 상환 v/12 · 잔고 3v + 1000i,
  잔고율 0.0027 · 공여율 0.0966, 대주 신규 v/1000 · 상환 v/1200 · 잔고 v/100 · 0 · 0.0002 (i mod 7 = 3이면 대주 null).
  대차 체결 v/4 · 상환 v/5 · 잔고 16v + 1000i · 잔고 금액 = 잔고 × c.
- 섹터(S12g, 가짜): 픽스처 "sectors" 트리·구성. 시가총액 = shares × (board last 또는 끝 봉 종가), 미국 × 1300 원화 환산(통화 KRW).
"""
from __future__ import annotations

import json
import time as _time
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo

from ..base import (
    OPEN_PHASES, ActivityFeed, Book, CreditDay, CreditSide, DailyFeed, DepthFeed, FlowDay, FxFeed, FxRate,
    InvestorFlowFeed, LendingDay, Level, LimitsFeed, ListingFeed, Market, MinuteFeed, Notice, NotFound, Ohlcv,
    PriceLimits, ProgramDay, Quote, QuoteFeed, Ranking, RankingFeed, RankingRow, Ref, Sector, SectorFeed, SectorMember,
    Session, SessionFeed, ShortDay,
    StockBrief, StockInfo, StockInfoFeed, Tick, Unavailable, Unsupported, aware,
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


TICK_S = 15  # 가짜 장 중 틱 (D127)
OPEN_AT = time(10, 0)  # 가짜 장 중 시계 시작 (끝 날, KST)


class OpenClock:
    """가짜 "장 중" 시계 (D127, 가짜): 끝 날 10:00 KST + 만든 뒤 지난 실제 시간. 틱 k = ⌊경과초 / 15⌋."""

    def __init__(self, end: date, mono: Any = _time.monotonic) -> None:
        self.start = datetime.combine(end, OPEN_AT, KST)
        self._mono = mono
        self._t0 = mono()

    def elapsed(self) -> float:
        return max(0.0, self._mono() - self._t0)

    def now(self) -> datetime:
        return (self.start + timedelta(seconds=self.elapsed())).astimezone(timezone.utc)

    def tick(self) -> int:
        return int(self.elapsed() // TICK_S)


class FakeFeeds:
    def __init__(self, fixture_path: Path | None = None, clock: OpenClock | None = None) -> None:
        self.fixture_path = fixture_path or FIXTURE_PATH  # 부를 때 읽음: 테스트가 실패 경로 픽스처로 바꿔 낄 수 있게
        self.clock = clock  # None = 가짜 기본 시계(장 마감), 값이 바뀌지 않음

    # ---- 가짜 장 중 (D127) --------------------------------------------------------------
    def _moving(self, scope: str) -> bool:
        """이 범위의 시장이 가짜 장 중 시계로 열려 있나. 기본 시계면 늘 False(값 고정)."""
        market = {"kr": "kr", "kr_index": "kr", "us": "us"}.get(scope)
        if self.clock is None or market is None:
            return False
        return self.session(market, self.clock.now()).phase in OPEN_PHASES  # type: ignore[arg-type]

    def _step(self, data: dict[str, Any], ref: Ref) -> Decimal:
        entry = self._entry(data, ref)
        q = entry.get("quote") if entry else None
        return Decimal(str(q["step"])) if q else Decimal(0)

    def _now_price(self, data: dict[str, Any], ref: Ref, last: Decimal) -> Decimal:
        """last' = last + step × ((k mod 5) − 2). 열린 시장이 아니면 last 그대로."""
        if not self._moving(ref.scope):
            return last
        k = self.clock.tick()  # type: ignore[union-attr]
        return last + self._step(data, ref) * (k % 5 - 2)

    def _live_bars(self, data: dict[str, Any], ref: Ref) -> list[Ohlcv]:
        """일봉 + 장 중이면 끝 날 봉: 시 그대로, 고 = max(고, last'), 저 = min(저, last'), 종 = last', 거래량 + 1000k."""
        bars = self._bars(data, ref)
        if not bars or not self._moving(ref.scope):
            return bars
        end = bars[-1]
        k = self.clock.tick()  # type: ignore[union-attr]
        price = self._now_price(data, ref, end.close)
        vol = None if end.volume is None else end.volume + 1000 * k
        return bars[:-1] + [Ohlcv(end.t, end.open, max(end.high, price), min(end.low, price), price, vol)]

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
            moving = self._moving(ref.scope)
            if row is not None:
                as_of = self.clock.now() if moving else aware(board.get(f"as_of_{ref.scope}", board.get("as_of")))  # type: ignore[union-attr]
                last = self._now_price(data, ref, Decimal(str(row["last"])))
                out[ref] = Quote(ref, last, as_of, CURRENCY[ref.scope])  # type: ignore[arg-type]
                continue
            try:
                bar = self._live_bars(data, ref)[-1]
            except Unavailable:
                continue  # 부분 결과: 없는 종목은 빠진다
            at = self.clock.now() if moving else None  # type: ignore[union-attr]
            out[ref] = Quote(ref, bar.close, at, CURRENCY.get(ref.scope) if ref.scope != "fx" else "KRW")  # type: ignore[arg-type]
        return out

    def daily(self, ref: Ref, since: date) -> list[Ohlcv]:
        return [b for b in self._live_bars(self._data(), ref) if b.t >= since]  # type: ignore[operator]

    def minutes(self, ref: Ref, day: date, after: datetime | None = None) -> list[Ohlcv]:
        if ref.scope != "kr":
            raise Unsupported(ref.scope)
        data = self._data()
        bars = self._bars(data, ref)
        close = next((b.close for b in bars if b.t == day), bars[-1].close)
        step = (bars[-1].high - bars[-1].close) / 10
        start = datetime.combine(day, time(9, 0), KST)
        out = []
        for i in range(390):  # 09:01 ~ 15:30, 봉 끝 시각
            c = close + step * (abs(i % 20 - 10) - 5)
            out.append(Ohlcv((start + timedelta(minutes=i + 1)).astimezone(timezone.utc), c, c + step, c - step, c,
                             1000 * (1 + i % 5)))
        if self._moving(ref.scope) and day == self.clock.now().astimezone(KST).date():  # type: ignore[union-attr]
            # 가짜 장 중 (D127): 봉 끝 ≤ 지금까지만, 마지막 봉 종가 = last'
            now = self.clock.now()  # type: ignore[union-attr]
            out = [b for b in out if b.t <= now]  # type: ignore[operator]
            if out:
                end = out[-1]
                price = self._now_price(data, ref, bars[-1].close)
                out[-1] = Ohlcv(end.t, end.open, max(end.high, price), min(end.low, price), price, end.volume)
        return out if after is None else [b for b in out if b.t > after]  # type: ignore[operator]

    def ranking(self, market: Market, kind: str) -> Ranking:
        data = self._data()
        board = data.get("board", {})
        if market not in board:
            raise Unavailable(f"fake: no board {market}")  # D99 실패 경로
        moving = self._moving(market)
        k = self.clock.tick() if moving else 0  # type: ignore[union-attr]
        rows = []
        for r in board[market]:
            ref = Ref(market, r["code"])
            last, base = Decimal(str(r["last"])), Decimal(str(r["base"]))
            volume, amount = int(r["volume"]), Decimal(str(r["amount"]))
            if moving and volume:  # 가짜 장 중 (D127). 거래량 0(거래정지) 행은 그대로
                volume, amount = volume + 1000 * k, amount + 1000 * k * last
                last = self._now_price(data, ref, last)
            rows.append(RankingRow(0, ref, last, base, (last - base) / base, volume, amount))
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
        as_of = self.clock.now() if moving else aware(board.get(f"as_of_{market}", board.get("as_of")))  # type: ignore[union-attr]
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

    # ---- 일별 동향 4종 (S12f, 가짜 공식) ----------------------------------------------------
    def _days(self, ref: Ref, count: int, skip: int) -> list[tuple[int, Ohlcv]]:
        if ref.scope != "kr":
            raise Unsupported(ref.scope)
        bars = self._bars(self._data(), ref)[::-1][skip:skip + count]  # 최신 먼저
        return list(enumerate(bars))

    def program(self, ref: Ref, count: int) -> list[ProgramDay]:
        out = []
        for i, b in self._days(ref, count, 0):
            v = b.volume or 0
            ab, a_s, nb, ns = v // 20, v // 25 + 100 * i, v // 5, v // 4 - 1000 * i
            out.append(ProgramDay(b.t, ab, a_s, ab - a_s, nb, ns, nb - ns))  # type: ignore[arg-type]
        return out

    def short_selling(self, ref: Ref, count: int) -> list[ShortDay]:
        out = []
        for i, b in self._days(ref, count, 1):
            v = b.volume or 0
            vol = v // 50
            rate = None if i == 1 or not v else Decimal(vol) / Decimal(v)
            out.append(ShortDay(b.t, vol, int(vol * b.close), rate, rate))  # type: ignore[arg-type]
        return out

    def credit(self, ref: Ref, count: int) -> list[CreditDay]:
        out = []
        for i, b in self._days(ref, count, 1):
            v = b.volume or 0
            margin = CreditSide(v // 10, v // 12, 3 * v + 1000 * i, Decimal("0.0027"), Decimal("0.0966"))
            loan = None if i % 7 == 3 else CreditSide(v // 1000, v // 1200, v // 100, Decimal("0"), Decimal("0.0002"))
            out.append(CreditDay(b.t, margin, loan))  # type: ignore[arg-type]
        return out

    def lending(self, ref: Ref, count: int) -> list[LendingDay]:
        out = []
        for i, b in self._days(ref, count, 1):
            v = b.volume or 0
            bal = 16 * v + 1000 * i
            out.append(LendingDay(b.t, v // 4, v // 5, bal, int(bal * b.close)))  # type: ignore[arg-type]
        return out

    # ---- 섹터 (S12g, 가짜) -------------------------------------------------------------------
    def sectors(self) -> list[Sector]:
        return [Sector(i, n, d, p) for i, n, d, p in self._data()["sectors"]["tree"]]

    def members(self, sector_id: str, market: Market) -> list[SectorMember]:
        data = self._data()
        codes = data["sectors"]["members"].get(market, {}).get(sector_id)
        if codes is None:
            if sector_id not in {t[0] for t in data["sectors"]["tree"]}:
                raise NotFound(sector_id)
            return []
        board = {r["code"]: r for r in data.get("board", {}).get(market, [])}
        out = []
        for code in codes:
            s = self._entry(data, Ref(market, code))
            if s is None:
                continue
            last = Decimal(str(board[code]["last"])) if code in board else (
                self._bars(data, Ref(market, code))[-1].close if "quote" in s else None)
            cap = None if not s.get("shares") or last is None else Decimal(s["shares"]) * last
            if cap is not None and market == "us":
                cap *= 1300
            out.append(SectorMember(code, s["name"], cap, "KRW"))
        return sorted(out, key=lambda m: (m.market_cap is None, -(m.market_cap or 0), m.code))

    # ---- 호가·체결 (S12e, 가짜 공식) -------------------------------------------------------
    def _depth_base(self, ref: Ref) -> tuple[Decimal, Decimal, int, datetime | None, datetime]:
        """(last', step, k, 호가 시각, 체결 기준 시각)."""
        data = self._data()
        if ref.scope not in ("kr", "us"):
            raise Unsupported(ref.scope)
        board = data.get("board", {})
        row = next((r for r in board.get(ref.scope, []) if r["code"] == ref.code), None)
        last = Decimal(str(row["last"])) if row is not None else self._bars(data, ref)[-1].close
        moving = self._moving(ref.scope)
        k = self.clock.tick() if moving else 0  # type: ignore[union-attr]
        price = self._now_price(data, ref, last)
        if moving:
            at = self.clock.now()  # type: ignore[union-attr]
            return price, self._step(data, ref), k, at, at
        at = aware(board.get(f"as_of_{ref.scope}", board.get("as_of")))
        end = datetime.combine(date.fromisoformat(data["end"]), time(20, 0), KST).astimezone(timezone.utc)
        return price, self._step(data, ref), k, at, at or end

    def book(self, ref: Ref) -> Book:
        price, step, k, at, _ = self._depth_base(ref)
        asks = [Level(price + step * i, Decimal(100 * i + 10 * (k % 3))) for i in range(1, 6)]
        bids = [Level(price - step * (i - 1), Decimal(100 * i + 10 * ((k + 1) % 3))) for i in range(1, 6)]
        return Book(at, CURRENCY[ref.scope], asks, bids)  # type: ignore[arg-type]

    def ticks(self, ref: Ref, count: int) -> list[Tick]:
        price, step, _, _, now = self._depth_base(ref)
        return [Tick(now - timedelta(seconds=3 * j), price - step * (j % 2), Decimal(10 * (j + 1)))
                for j in range(min(10, count))]


class FakeProvider:
    name = "fake"
    owner = "fake"

    def __init__(self, fixture_path: Path | None = None, session: str | None = None, mono: Any = None) -> None:
        """session = "open"이면 가짜 장 중 시계(D127). mono = 테스트용 경과 시계(기본 time.monotonic)."""
        self._feeds = FakeFeeds(fixture_path)
        if session == "open":
            self._feeds.clock = OpenClock(self._feeds.end(), mono or _time.monotonic)

    def connected(self) -> bool:
        return True

    def now(self) -> datetime:
        """가짜 모드 시계 = 픽스처 끝 날짜 저녁(KST, 장 마감). 표시 범위가 실제 오늘에 따라 잘리지 않게.
        가짜 장 중이면 끝 날 10:00 KST + 경과 (D127)."""
        if self._feeds.clock is not None:
            return self._feeds.clock.now()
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
            DepthFeed: (f, kr_us),  # 가짜 공식 호가·체결 (S12e)
            ActivityFeed: (f, frozenset({"kr"})),  # 국내만 = 미국 "지원 안 함" 경로 (S12f)
            SectorFeed: (f, kr_us),  # 가짜 섹터 2개 (S12g)
        }
