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
    DailyFeed, FlowDay, FxFeed, FxRate, InvestorFlowFeed, LimitsFeed, ListingFeed, Market, MinuteFeed, NotConnected,
    Notice, Ohlcv, PriceLimits, Quote, QuoteFeed, Ranking, RankingFeed, RankingRow, Ref, Session, SessionFeed,
    StockBrief, StockInfo, StockInfoFeed, Unavailable, Unsupported, aware, day_of, dec, need_dec, to_int,
)
from ..http import ProviderHttp
from . import client as c

KST = ZoneInfo("Asia/Seoul")
ET = ZoneInfo("America/New_York")
TZ = {"kr": KST, "kr_index": KST, "us": ET}
PAGE = 200
MAX_PAGES = 12  # 5년 + 200일 ≈ 8페이지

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

    def minutes(self, ref: Ref, day: date) -> list[Ohlcv]:
        tz = TZ.get(ref.scope)
        if tz is None:
            raise Unsupported(ref.scope)
        shift = timedelta(minutes=1) if ref.scope == "kr_index" else timedelta(0)  # 지표는 봉 시작 → 끝
        before = None
        if day < self.now().astimezone(tz).date():
            before = datetime.combine(day, time(23, 59), tz).isoformat()
        rows = self._pages(ref, "1m", PAGE, before, lambda t: t.astimezone(tz).date() < day)
        bars = {t + shift: r for t, r in rows if (t + shift - timedelta(minutes=1)).astimezone(tz).date() == day}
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
        return Ranking(aware(inner.get("rankedAt")), currency, rows)  # type: ignore[arg-type]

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
        today_open = False
        for which in ("previousBusinessDay", "today", "nextBusinessDay"):
            got = self._windows(market, inner.get(which))
            windows += got
            today_open = today_open or (which == "today" and bool(got))
        now_utc = now.astimezone(timezone.utc)
        phase = next((p for start, end, p in windows if start <= now_utc < end), None)
        if phase is None:
            phase = "closed" if today_open else "holiday"
        edges = sorted(t for start, end, _ in windows for t in (start, end) if t > now_utc)
        return Session(market, day_of(today["date"]), phase, edges[0] if edges else None)  # type: ignore[arg-type]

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


class TossProvider:
    name = "toss"

    def __init__(self, creds: tuple[str, Any] | None, url: str = c.HOST, data_dir: Any = c.DATA_DIR,
                 transport: Any = None, now: Callable[[], datetime] = _now_utc,
                 clock: Callable[[], float] | None = None, sleep: Callable[[float], None] | None = None) -> None:
        self.owner = creds[0] if creds else ""
        http = c.make_http(creds[0], creds[1], url, data_dir, transport, clock, sleep) if creds else None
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
        }
