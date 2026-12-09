"""토스 기능 구현 (S11.arch 2절). 응답 문자열 → Decimal·aware 시각·우리 코드로만 바꿔서 낸다(D108).

첫 실호출 확인(catalog.md 끝, 2026-12-08): 국내 1d timestamp = 그날 00:00 KST, 미국 1d = 미국 날짜 00:00 ET
→ 일봉 날짜는 거래소 현지 시간대로 읽는다. 오늘 봉 포함(미국은 진행 중 봉). 시장 지표 timestamp는 null일 수 있다.
분봉: 종목 1m timestamp = 봉 끝, 지표 캔들 timestamp = 봉 시작 → 지표는 +1분 해서 봉 끝으로 맞춘다.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo

from ..base import (
    ActivityFeed, Book, CreditDay, CreditSide, DailyFeed, DepthFeed, FlowDay, FxFeed, FxRate, InvestorFlowFeed, LendingDay,
    Level, LimitsFeed, ListingFeed, Market, MinuteFeed, NotConnected, Notice, Ohlcv, PriceLimits, ProgramDay, Quote,
    QuoteFeed, Ranking, RankingFeed, RankingRow, Ref, Sector, SectorFeed, SectorMember, Session, SessionFeed, ShortDay,
    StockBrief, StockInfo, StockInfoFeed, Tick, Unavailable, Unsupported, aware, day_of, dec, need_dec, to_int,
)
from ..http import ProviderHttp
from . import client as c

KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")
TZ = {"kr": KST, "kr_index": KST, "us": ET}
PAGE = 200
MAX_PAGES = 12  # 5년 + 200일 ≈ 8페이지, 미국 1분봉 하루 ≈ 8페이지
US_DAY_SHIFT = timedelta(hours=4)

SEGMENTS: dict[str, tuple[str, ...]] = {"kr": ("KOSPI", "KOSDAQ"), "us": ("NYSE", "NASDAQ", "AMEX")}
KIND = {"STOCK": "stock", "FOREIGN_STOCK": "stock", "DEPOSITARY_RECEIPT": "dr", "INFRASTRUCTURE_FUND": "fund",
        "REIT": "reit", "ETF": "etf", "FOREIGN_ETF": "etf", "ETN": "etn"}
RANK_TYPE = {"amount": "MARKET_TRADING_AMOUNT", "volume": "MARKET_TRADING_VOLUME", "gainers": "TOP_GAINERS",
             "losers": "TOP_LOSERS"}
COUNTRY = {"kr": "KR", "us": "US"}
CURRENCIES = ("KRW", "USD")
SESSION_KEYS = {"kr": (("preMarket", "pre"), ("regularMarket", "regular"), ("afterMarket", "after")),
                "us": (("dayMarket", "day"), ("preMarket", "pre"), ("regularMarket", "regular"),
                       ("afterMarket", "after"))}


def _result(body: Any, kind: type) -> Any:
    inner = body.get("result") if isinstance(body, dict) else None
    if not isinstance(inner, kind):
        raise Unavailable("shape: result")
    return inner


def _rows(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        raise Unavailable("shape: list")
    return [r for r in items if isinstance(r, dict)]


def _currency(value: Any) -> str | None:
    return value if value in CURRENCIES else None


def _chunks(items: list[str], n: int = c.BATCH) -> Iterable[list[str]]:
    for i in range(0, len(items), n):
        yield items[i:i + n]


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _amount_currency(rows: list[RankingRow], currency: str | None) -> str | None:
    """거래대금 통화 판정: 토스 미국 순위는 currency=USD인데 tradingAmount가 원화 환산으로 온다(2026-12-08 실호출,
    NVDA 거래대금 ÷ (가격 × 거래량) ≈ 1,300). 가운데 값 비율이 100을 넘으면 원화로 본다."""
    if currency != "USD":
        return currency
    ratios = sorted(r.amount / (r.last * r.volume) for r in rows if r.amount and r.volume and r.last > 0)
    if not ratios:
        return currency
    return "KRW" if ratios[len(ratios) // 2] > 100 else currency


class TossFeeds:
    """토스가 주는 기능 전부를 한 객체에. http가 None이면(키 없음) 어느 메서드든 NotConnected, 외부 호출 0."""

    def __init__(self, http: ProviderHttp | None, now: Callable[[], datetime] = _now_utc) -> None:
        self.http = http
        self.now = now

    def _get(self, template: str, path_args: Mapping[str, str] | None = None,
             params: Mapping[str, str] | None = None) -> Any:
        if self.http is None:
            raise NotConnected("toss")
        return self.http.get(template, path_args, params)

    # ---- ListingFeed ------------------------------------------------------------------
    def universe(self, market: Market) -> list[StockBrief]:
        out: list[StockBrief] = []
        for segment in SEGMENTS[market]:
            for r in _rows(_result(self._get(c.STOCKS_ALL, params={"market": segment, "status": "ACTIVE"}), list)):
                sym, name = r.get("symbol"), r.get("name")
                if not isinstance(sym, str) or not isinstance(name, str) or not name.strip():
                    continue
                out.append(StockBrief(Ref(market, c.to_code(market, sym)), name.strip(),
                                      KIND.get(str(r.get("securityType")), "other"), r.get("isCommonShare") is True,
                                      segment))
        return out

    # ---- StockInfoFeed ----------------------------------------------------------------
    def info(self, refs: Sequence[Ref]) -> dict[Ref, StockInfo]:
        by_symbol = {c.to_symbol(r): r for r in refs if r.scope in ("kr", "us")}
        out: dict[Ref, StockInfo] = {}
        for chunk in _chunks(list(by_symbol)):
            for r in _rows(_result(self._get(c.STOCKS, params={"symbols": ",".join(chunk)}), list)):
                ref = by_symbol.get(str(r.get("symbol")))
                if ref is None or not isinstance(r.get("name"), str):
                    continue
                detail = r.get("koreanMarketDetail")
                suspended = detail.get("krxTradingSuspended") if isinstance(detail, dict) else None
                shares = to_int(r.get("sharesOutstanding"))
                out[ref] = StockInfo(
                    ref=ref, name=r["name"], name_en=r.get("englishName") if isinstance(r.get("englishName"), str) else None,
                    segment=str(r.get("market") or ""), kind=KIND.get(str(r.get("securityType")), "other"),
                    common=r.get("isCommonShare") is True, listed_on=day_of(r.get("listDate")),
                    shares=shares if shares and shares > 0 else None, leverage=dec(r.get("leverageFactor")),
                    suspended=suspended if isinstance(suspended, bool) else None,
                    currency=_currency(r.get("currency")),  # type: ignore[arg-type]
                )
        return out

    # ---- QuoteFeed --------------------------------------------------------------------
    def quotes(self, refs: Sequence[Ref]) -> dict[Ref, Quote]:
        out: dict[Ref, Quote] = {}
        stocks = {c.to_symbol(r): r for r in refs if r.scope in ("kr", "us")}
        for chunk in _chunks(list(stocks)):
            for r in _rows(_result(self._get(c.PRICES, params={"symbols": ",".join(chunk)}), list)):
                ref, last = stocks.get(str(r.get("symbol"))), dec(r.get("lastPrice"))
                if ref is not None and last is not None:
                    out[ref] = Quote(ref, last, aware(r.get("timestamp")), _currency(r.get("currency")))  # type: ignore[arg-type]
        indices = {c.INDEX_SYMBOL[r.code]: r for r in refs if r.scope == "kr_index" and r.code in c.INDEX_SYMBOL}
        if indices:
            for r in _rows(_result(self._get(c.INDICATOR_PRICES, params={"symbols": ",".join(indices)}), list)):
                ref, last = indices.get(str(r.get("symbol"))), dec(r.get("lastPrice"))
                if ref is not None and last is not None:
                    out[ref] = Quote(ref, last, aware(r.get("timestamp")), None)
        for ref in refs:
            if ref.scope == "fx" and ref.code == "USDKRW":
                fx = self.rate("USDKRW")
                out[ref] = Quote(ref, fx.mid, fx.at, "KRW")
        return out

    # ---- DailyFeed · MinuteFeed -------------------------------------------------------
    def _candles(self, ref: Ref, interval: str, count: int, before: str | None) -> tuple[list[dict[str, Any]], str | None]:
        params = {"interval": interval, "count": str(count)}
        if before:
            params["before"] = before
        if ref.scope == "kr_index":
            body = self._get(c.INDICATOR_CANDLES, {"symbol": c.to_symbol(ref)}, params)
        elif ref.scope in ("kr", "us"):
            body = self._get(c.CANDLES, params={"symbol": c.to_symbol(ref), "adjusted": "true", **params})
        else:
            raise Unsupported(ref.scope)
        inner = _result(body, dict)
        nxt = inner.get("nextBefore")
        return _rows(inner.get("candles")), nxt if isinstance(nxt, str) and nxt else None

    @staticmethod
    def _bar(r: dict[str, Any], t: date | datetime) -> Ohlcv:
        close = need_dec(r.get("closePrice"), "closePrice")
        return Ohlcv(t, dec(r.get("openPrice")) or close, dec(r.get("highPrice")) or close,
                     dec(r.get("lowPrice")) or close, close, to_int(r.get("volume")))

    def _pages(self, ref: Ref, interval: str, count: int, before: str | None,
               older_than: Callable[[datetime], bool]) -> list[tuple[datetime, dict[str, Any]]]:
        """최신순 페이지를 older_than(가장 오래된 봉)이 참이 될 때까지. (시각, 행) 목록."""
        rows: list[tuple[datetime, dict[str, Any]]] = []
        for _ in range(MAX_PAGES):
            page, before = self._candles(ref, interval, count, before)
            for r in page:
                t = aware(r.get("timestamp"))
                if t is None:
                    raise Unavailable("shape: timestamp")
                rows.append((t, r))
            if not page or before is None or older_than(rows[-1][0]):
                break
        return rows

    def daily(self, ref: Ref, since: date) -> list[Ohlcv]:
        tz = TZ.get(ref.scope)
        if tz is None:
            raise Unsupported(ref.scope)
        today = self.now().astimezone(tz).date()
        count = max(2, min(PAGE, (today - since).days + 2))
        rows = self._pages(ref, "1d", count, None, lambda t: t.astimezone(tz).date() < since)
        bars = {t.astimezone(tz).date(): r for t, r in rows}
        return [self._bar(r, d) for d, r in sorted(bars.items()) if d >= since]

    @staticmethod
    def business_day(scope: str, end: datetime) -> date:
        """분봉(봉 끝 시각)이 속한 영업일. 미국 영업일 = 데이마켓(전날 20:00 ET)부터 애프터마켓(20:00 ET)까지
        (토스 장 운영 US: dayMarket 10:00 KST = 20:00 ET 전날, 2026-12-08 실호출) → 봉 시작 + 4시간의 ET 날짜."""
        start = end - timedelta(minutes=1)
        if scope == "us":
            start += US_DAY_SHIFT
        return start.astimezone(TZ[scope]).date()

    def minutes(self, ref: Ref, day: date, after: datetime | None = None) -> list[Ohlcv]:
        """그 영업일 1분봉(오름차순, t = 봉 끝). after가 있으면 그 시각 뒤 봉만(장중 이어 받기: 최신 페이지만)."""
        tz = TZ.get(ref.scope)
        if tz is None:
            raise Unsupported(ref.scope)
        # 시각은 받은 그대로(D118): 종목·지표 모두 timestamp = 화면 시각. 지표 문서는 "봉 시작"이지만 실제 응답이
        # 09:01~15:30(390개)이라 1분을 더하면 09:02~15:31로 밀린다
        before = None
        if day < self.business_day(ref.scope, self.now() + timedelta(minutes=1)):
            end = datetime.combine(day + timedelta(days=1), time(0, 0), tz)
            if ref.scope == "us":
                end -= US_DAY_SHIFT
            before = (end + timedelta(minutes=1)).isoformat()

        def done(t: datetime) -> bool:
            return self.business_day(ref.scope, t) < day or (after is not None and t <= after)

        rows = self._pages(ref, "1m", PAGE, before, done)
        bars = {t: r for t, r in rows if self.business_day(ref.scope, t) == day and (after is None or t > after)}
        return [self._bar(r, t) for t, r in sorted(bars.items())]

    # ---- RankingFeed ------------------------------------------------------------------
    def ranking(self, market: Market, kind: str) -> Ranking:
        if market not in COUNTRY or kind not in RANK_TYPE:
            raise Unsupported(f"{market}/{kind}")
        inner = _result(self._get(c.RANKINGS, params={"type": RANK_TYPE[kind], "marketCountry": COUNTRY[market],
                                                      "duration": "1d", "count": "100"}), dict)
        rows: list[RankingRow] = []
        currency = None
        for r in _rows(inner.get("rankings")):
            price = r.get("price") if isinstance(r.get("price"), dict) else {}
            last, sym = dec(price.get("lastPrice")), r.get("symbol")
            if last is None or not isinstance(sym, str) or not sym.strip():
                continue
            currency = currency or _currency(r.get("currency"))
            rows.append(RankingRow(rank=to_int(r.get("rank")) or len(rows) + 1, ref=Ref(market, c.to_code(market, sym)),
                                   last=last, base=dec(price.get("basePrice")), change=dec(price.get("changeRate")),
                                   volume=to_int(r.get("tradingVolume")), amount=dec(r.get("tradingAmount"))))
        rows.sort(key=lambda x: x.rank)
        return Ranking(aware(inner.get("rankedAt")), currency, rows, _amount_currency(rows, currency))  # type: ignore[arg-type]

    # ---- InvestorFlowFeed -------------------------------------------------------------
    def investor_flow(self, ref: Ref, count: int) -> list[FlowDay]:
        if ref.scope != "kr":
            raise Unsupported(ref.scope)
        out: list[FlowDay] = []
        until: str | None = None
        while len(out) < count:
            params = {"count": str(min(100, count - len(out)))}
            if until:
                params["until"] = until
            inner = _result(self._get(c.INVESTOR_TRADING, {"symbol": c.to_symbol(ref)}, params), dict)
            records = _rows(inner.get("records"))
            for r in records:
                day = day_of(r.get("date"))
                if day is None:
                    raise Unavailable("shape: date")

                def net(key: str) -> int | None:
                    v = r.get(key)
                    return to_int(v.get("netBuyVolume")) if isinstance(v, dict) else None

                holding = r.get("foreignerHolding")
                out.append(FlowDay(day, net("individual"), net("foreigner"), net("institution"),
                                   net("otherCorporation"),
                                   dec(holding.get("holdingRate")) if isinstance(holding, dict) else None,
                                   provisional=r.get("individual") is None))
            nxt = inner.get("nextUntil")
            if not records or not isinstance(nxt, str) or not nxt:
                break
            until = nxt
        return out[:count]

    # ---- SessionFeed ------------------------------------------------------------------
    def session(self, market: Market, now: datetime) -> Session:
        inner = _result(self._get(c.CALENDAR_KR if market == "kr" else c.CALENDAR_US), dict)
        today = inner.get("today")
        if not isinstance(today, dict) or day_of(today.get("date")) is None:
            raise Unavailable("shape: today")
        windows: list[tuple[datetime, datetime, str]] = []
        today_windows: list[tuple[datetime, datetime, str]] = []
        for which in ("previousBusinessDay", "today", "nextBusinessDay"):
            got = self._windows(market, inner.get(which))
            windows += got
            if which == "today":
                today_windows = got
        now_utc = now.astimezone(timezone.utc)
        phase = next((p for start, end, p in windows if start <= now_utc < end), None)
        if phase is None:
            if not today_windows:
                phase = "holiday"
            elif now_utc < min(start for start, _, _ in today_windows):
                phase = "before"
            else:
                phase = "closed"
        edges = sorted(t for start, end, _ in windows for t in (start, end) if t > now_utc)
        prev = inner.get("previousBusinessDay")
        return Session(market, day_of(today["date"]), phase, edges[0] if edges else None,  # type: ignore[arg-type]
                       day_of(prev.get("date")) if isinstance(prev, dict) else None)

    @staticmethod
    def _windows(market: str, day: Any) -> list[tuple[datetime, datetime, str]]:
        if not isinstance(day, dict):
            return []
        holder = day.get("integrated") if market == "kr" else day
        if not isinstance(holder, dict):
            return []
        out = []
        for key, phase in SESSION_KEYS[market]:
            s = holder.get(key)
            if isinstance(s, dict):
                start, end = aware(s.get("startTime")), aware(s.get("endTime"))
                if start and end:
                    out.append((start, end, phase))
        return out

    # ---- LimitsFeed -------------------------------------------------------------------
    def limits(self, ref: Ref) -> PriceLimits:
        inner = _result(self._get(c.PRICE_LIMITS, params={"symbol": c.to_symbol(ref)}), dict)
        at = aware(inner.get("timestamp"))
        if at is None:
            raise Unavailable("shape: timestamp")
        return PriceLimits(dec(inner.get("upperLimitPrice")), dec(inner.get("lowerLimitPrice")), at)

    def notices(self, ref: Ref) -> list[Notice]:
        rows = _rows(_result(self._get(c.WARNINGS, {"symbol": c.to_symbol(ref)}), list))
        return [Notice(str(r["warningType"]), day_of(r.get("startDate")), day_of(r.get("endDate")))
                for r in rows if isinstance(r.get("warningType"), str)]

    # ---- FxFeed -----------------------------------------------------------------------
    def rate(self, pair: str, at: datetime | None = None) -> FxRate:
        if pair != "USDKRW":
            raise Unsupported(pair)
        params = {"baseCurrency": "USD", "quoteCurrency": "KRW"}
        if at is not None:
            params["dateTime"] = at.astimezone(KST).isoformat(timespec="seconds")
        inner = _result(self._get(c.EXCHANGE_RATE, params=params), dict)
        valid = aware(inner.get("validFrom"))
        if valid is None:
            raise Unavailable("shape: validFrom")
        return FxRate(pair, need_dec(inner.get("midRate"), "midRate"), valid)

    # ---- ActivityFeed (S12f, D125) ----------------------------------------------------
    def _records(self, template: str, ref: Ref, count: int) -> list[tuple[date, dict[str, Any]]]:
        """국내만(미국은 부르기 전에 Unsupported, 외부 호출 0). nextUntil로 count까지. (날짜, 기록) 최신 먼저."""
        if ref.scope != "kr":
            raise Unsupported(ref.scope)
        out: list[tuple[date, dict[str, Any]]] = []
        until: str | None = None
        while len(out) < count:
            params = {"count": str(min(100, count - len(out)))}
            if until:
                params["until"] = until
            inner = _result(self._get(template, {"symbol": c.to_symbol(ref)}, params), dict)
            records = _rows(inner.get("records"))
            for r in records:
                day = day_of(r.get("date"))
                if day is None:
                    raise Unavailable("shape: date")
                out.append((day, r))
            nxt = inner.get("nextUntil")
            if not records or not isinstance(nxt, str) or not nxt:
                break
            until = nxt
        return out[:count]

    def program(self, ref: Ref, count: int) -> list[ProgramDay]:
        def side(v: Any) -> tuple[int | None, int | None, int | None]:
            if not isinstance(v, dict):
                return None, None, None
            return to_int(v.get("buyVolume")), to_int(v.get("sellVolume")), to_int(v.get("netBuyVolume"))

        return [ProgramDay(d, *side(r.get("arbitrage")), *side(r.get("nonArbitrage")))
                for d, r in self._records(c.PROGRAM_TRADES, ref, count)]

    def short_selling(self, ref: Ref, count: int) -> list[ShortDay]:
        return [ShortDay(d, to_int(r.get("shortSellingVolume")), to_int(r.get("shortSellingAmount")),
                         dec(r.get("shortSellingVolumeRate")), dec(r.get("shortSellingAmountRate")))
                for d, r in self._records(c.SHORT_SELLING, ref, count)]

    def credit(self, ref: Ref, count: int) -> list[CreditDay]:
        def side(v: Any) -> CreditSide | None:
            if not isinstance(v, dict):
                return None
            return CreditSide(to_int(v.get("newQuantity")), to_int(v.get("returnQuantity")),
                              to_int(v.get("balanceQuantity")), dec(v.get("balanceRate")), dec(v.get("tradingRate")))

        return [CreditDay(d, side(r.get("marginLoan")), side(r.get("stockLoan")))
                for d, r in self._records(c.CREDIT_TRADES, ref, count)]

    def lending(self, ref: Ref, count: int) -> list[LendingDay]:
        return [LendingDay(d, to_int(r.get("executionQuantity")), to_int(r.get("repaymentQuantity")),
                           to_int(r.get("balanceQuantity")), to_int(r.get("balanceAmount")))
                for d, r in self._records(c.SECURITIES_LENDING, ref, count)]

    # ---- SectorFeed (S12g, D126) ------------------------------------------------------
    def sectors(self) -> list[Sector]:
        out: list[Sector] = []
        for r in _rows(_result(self._get(c.SECTORS), dict).get("sectors")):
            sid, name, depth = r.get("sectorId"), r.get("name"), r.get("depth")
            if not isinstance(sid, str) or not isinstance(name, str) or not isinstance(depth, int):
                raise Unavailable("shape: sector")
            parent = r.get("parentSectorId")
            out.append(Sector(sid, name, depth, parent if isinstance(parent, str) and parent else None))
        return out

    def members(self, sector_id: str, market: Market) -> list[SectorMember]:
        if market not in COUNTRY:
            raise Unsupported(market)
        inner = _result(self._get(c.SECTOR_STOCKS, {"sectorId": sector_id}, {"marketCountry": COUNTRY[market]}), dict)
        out: list[SectorMember] = []
        for r in _rows(inner.get("stocks")):
            sym, name = r.get("symbol"), r.get("name")
            if not isinstance(sym, str) or not sym.strip() or not isinstance(name, str):
                continue
            out.append(SectorMember(c.to_code(market, sym), name.strip(), dec(r.get("marketCapitalization")),
                                    _currency(r.get("currency"))))  # type: ignore[arg-type]
        return out

    # ---- DepthFeed (S12e, D124) -------------------------------------------------------
    def book(self, ref: Ref) -> Book:
        """호가: 응답에 온 단계 전부, 순서 그대로(asks 낮은 가격순, bids 높은 가격순). 시각 null 허용."""
        if ref.scope not in ("kr", "us"):
            raise Unsupported(ref.scope)
        inner = _result(self._get(c.ORDERBOOK, params={"symbol": c.to_symbol(ref)}), dict)

        def levels(key: str) -> list[Level]:
            return [Level(need_dec(r.get("price"), "price"), need_dec(r.get("volume"), "volume"))
                    for r in _rows(inner.get(key) if inner.get(key) is not None else [])]

        return Book(aware(inner.get("timestamp")), _currency(inner.get("currency")), levels("asks"),  # type: ignore[arg-type]
                    levels("bids"))

    def ticks(self, ref: Ref, count: int) -> list[Tick]:
        """최근 체결(당일), 최신 먼저. count는 1~50(실호출 확인)."""
        if ref.scope not in ("kr", "us"):
            raise Unsupported(ref.scope)
        n = max(1, min(c.TRADES_MAX, count))
        out: list[Tick] = []
        for r in _rows(_result(self._get(c.TRADES, params={"symbol": c.to_symbol(ref), "count": str(n)}), list)):
            at = aware(r.get("timestamp"))
            if at is None:
                raise Unavailable("shape: timestamp")
            out.append(Tick(at, need_dec(r.get("price"), "price"), need_dec(r.get("volume"), "volume")))
        return out


class TossProvider:
    name = "toss"

    def __init__(self, creds: tuple[str, Any] | None, url: str = c.HOST, data_dir: Any = c.DATA_DIR,
                 transport: Any = None, now: Callable[[], datetime] = _now_utc,
                 clock: Callable[[], float] | None = None, sleep: Callable[[float], None] | None = None,
                 edge: tuple[float, float] | None = c.EDGE) -> None:
        self.owner = creds[0] if creds else ""
        http = c.make_http(creds[0], creds[1], url, data_dir, transport, clock, sleep, edge) if creds else None
        self._feeds = TossFeeds(http, now)

    def __repr__(self) -> str:
        return "TossProvider(<hidden>)"

    def connected(self) -> bool:
        return self._feeds.http is not None

    def feeds(self) -> Mapping[type, tuple[object, frozenset[str]]]:
        f = self._feeds
        kr_us = frozenset({"kr", "us"})
        return {
            ListingFeed: (f, kr_us),
            StockInfoFeed: (f, kr_us),
            QuoteFeed: (f, frozenset({"kr", "us", "kr_index", "fx"})),
            DailyFeed: (f, frozenset({"kr", "us", "kr_index"})),
            MinuteFeed: (f, frozenset({"kr", "us", "kr_index"})),
            RankingFeed: (f, kr_us),
            InvestorFlowFeed: (f, frozenset({"kr"})),
            SessionFeed: (f, kr_us),
            LimitsFeed: (f, kr_us),  # 미국은 값이 null로 옴 → 칸 숨김
            FxFeed: (f, frozenset({"fx"})),
            DepthFeed: (f, kr_us),  # 미국 호가 200 (2026-12-09 실호출, catalog.md 끝)
            ActivityFeed: (f, frozenset({"kr"})),  # 국내 전용(미국 400 unsupported-market) → 미국은 경로표에서 Unsupported
            SectorFeed: (f, kr_us),
        }
