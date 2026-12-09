"""공급자 중립 도메인 모델 + 기능 Protocol + 오류 (S11.arch 2~5절, D107·D108·D110).

규칙 (D108)
- 숫자는 문자열 → Decimal만(float 금지). 반올림은 응답 직전 chart.round_price 한 곳. 비율은 소수(0.0125).
- 시각 `at`은 aware datetime(UTC로 정규화). 일봉 `t`는 거래소 현지 날짜(date), 분봉 `t`는 봉 끝 시각(aware).
- 밖으로는 우리 코드(Ref)만. 공급자 심볼 변환은 각 공급자 안에서.
- 다건(quotes·info)은 받은 것만 dict에(빠진 키 = 그 종목 없음). 시계열은 전부 아니면 예외.
- 공급자 예외는 ProviderError 6종으로만 밖에 나간다.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, Mapping, Optional, Protocol, Sequence

Market = Literal["kr", "us"]
Scope = Literal["kr", "us", "kr_index", "us_index", "fx"]
SCOPES: tuple[str, ...] = ("kr", "us", "kr_index", "us_index", "fx")
Currency = Optional[Literal["KRW", "USD"]]  # 지수·금리 = None
RankKind = Literal["amount", "volume", "gainers", "losers"]
RANK_KINDS: tuple[str, ...] = ("amount", "volume", "gainers", "losers")
# 장 상태: before(오늘 첫 세션 전) pre(프리마켓·장전 시간외) regular(정규장) after(애프터) day(미국 데이마켓)
# closed(오늘 세션 끝남) holiday(오늘 세션 없음). 열려 있음 = OPEN_PHASES
PHASES: tuple[str, ...] = ("before", "pre", "regular", "after", "day", "closed", "holiday")
OPEN_PHASES: frozenset[str] = frozenset({"pre", "regular", "after", "day"})


@dataclass(frozen=True)
class Ref:
    """우리 코드. 공급자 심볼 아님 ("005930" | "AAPL" | "BRK-B" | "KS11" | "USDKRW")."""

    scope: Scope
    code: str


@dataclass(frozen=True)
class StockBrief:
    """목록 한 줄. segment = 상장 시장(KOSPI·KOSDAQ·NYSE·NASDAQ·AMEX). shares는 목록이 같이 줄 때만(FDR 국내, D84)."""

    ref: Ref
    name: str
    kind: str  # stock|etf|etn|reit|dr|fund|other
    common: bool
    segment: str
    shares: int | None = None
    name_en: str | None = None


@dataclass(frozen=True)
class StockInfo:
    ref: Ref
    name: str
    name_en: str | None
    segment: str
    kind: str
    common: bool
    listed_on: date | None
    shares: int | None
    leverage: Decimal | None
    suspended: bool | None
    currency: Currency


@dataclass(frozen=True)
class Quote:
    ref: Ref
    last: Decimal
    at: datetime | None
    currency: Currency


@dataclass(frozen=True)
class Ohlcv:
    t: date | datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int | None


@dataclass(frozen=True)
class RankingRow:
    rank: int
    ref: Ref
    last: Decimal
    base: Decimal | None
    change: Decimal | None  # 소수 비율
    volume: int | None
    amount: Decimal | None


@dataclass(frozen=True)
class Ranking:
    as_of: datetime | None
    currency: Currency
    rows: list[RankingRow]
    amount_currency: Currency = None  # 거래대금 통화. 토스 미국 순위는 가격 USD, 거래대금 원화 환산(2026-12-08 확인)


@dataclass(frozen=True)
class FlowDay:
    """투자자별 순매수 주식 수. 당일 잠정치는 개인·기타법인이 None, provisional = True."""

    day: date
    individual: int | None
    foreign: int | None
    institution: int | None
    other: int | None
    foreign_rate: Decimal | None  # 외국인 보유율, 소수
    provisional: bool


@dataclass(frozen=True)
class Session:
    market: Market
    day: date  # 그 시장의 "오늘" 영업일 (토스 장 운영 today.date, 미국은 미국 날짜)
    phase: str
    next_change: datetime | None
    prev_day: date | None = None  # 전 영업일


@dataclass(frozen=True)
class PriceLimits:
    upper: Decimal | None
    lower: Decimal | None
    at: datetime


@dataclass(frozen=True)
class Notice:
    """거래소 지정 사항. code는 받은 그대로(모르는 코드 허용)."""

    code: str
    start: date | None
    end: date | None


@dataclass(frozen=True)
class FxRate:
    pair: str
    mid: Decimal
    at: datetime


@dataclass(frozen=True)
class Level:
    """호가 한 단계 (S12e, D124). 수량은 Decimal(미국 소수 수량 가능)."""

    price: Decimal
    volume: Decimal


@dataclass(frozen=True)
class Book:
    """호가. asks 낮은 가격순, bids 높은 가격순(응답 그대로). 시각이 없으면 None."""

    at: datetime | None
    currency: Currency
    asks: list[Level]
    bids: list[Level]


@dataclass(frozen=True)
class Tick:
    """체결 한 건. 매수·매도 구분은 응답에 없어 두지 않는다."""

    at: datetime
    price: Decimal
    volume: Decimal


# ---- 기능 (capability = Protocol 클래스 자체, D107) ------------------------------------

class ListingFeed(Protocol):
    def universe(self, market: Market) -> list[StockBrief]: ...


class StockInfoFeed(Protocol):
    def info(self, refs: Sequence[Ref]) -> dict[Ref, StockInfo]: ...


class QuoteFeed(Protocol):
    def quotes(self, refs: Sequence[Ref]) -> dict[Ref, Quote]: ...


class DailyFeed(Protocol):
    def daily(self, ref: Ref, since: date) -> list[Ohlcv]: ...  # 오름차순, 진행 중 봉 포함 가능


class MinuteFeed(Protocol):
    def minutes(self, ref: Ref, day: date, after: datetime | None = None) -> list[Ohlcv]: ...  # after 뒤 봉만


class RankingFeed(Protocol):
    def ranking(self, market: Market, kind: RankKind) -> Ranking: ...  # duration 1d 고정 (D94)


class InvestorFlowFeed(Protocol):
    def investor_flow(self, ref: Ref, count: int) -> list[FlowDay]: ...


class SessionFeed(Protocol):
    def session(self, market: Market, now: datetime) -> Session: ...


class LimitsFeed(Protocol):
    def limits(self, ref: Ref) -> PriceLimits: ...

    def notices(self, ref: Ref) -> list[Notice]: ...


class FxFeed(Protocol):
    def rate(self, pair: str, at: datetime | None = None) -> FxRate: ...


@dataclass(frozen=True)
class ProgramDay:
    """프로그램매매 하루 (S12f, D125). 주식 수, 순매수 = 매수 − 매도(응답 값 그대로)."""

    day: date
    arb_buy: int | None
    arb_sell: int | None
    arb_net: int | None
    non_buy: int | None
    non_sell: int | None
    non_net: int | None


@dataclass(frozen=True)
class ShortDay:
    """공매도 하루. 금액 원, 비중은 소수(0.00787 = 0.787%), 분모 없는 날 None."""

    day: date
    volume: int | None
    amount: int | None
    volume_rate: Decimal | None
    amount_rate: Decimal | None


@dataclass(frozen=True)
class CreditSide:
    """신용융자 또는 신용대주 한쪽. 수량 주, 비율 소수(잔고율·공여율)."""

    new: int | None
    repaid: int | None
    balance: int | None
    balance_rate: Decimal | None
    supply_rate: Decimal | None


@dataclass(frozen=True)
class CreditDay:
    """신용 하루. 그날 한쪽 데이터만 있으면 다른 쪽 None(응답 그대로)."""

    day: date
    margin: CreditSide | None
    stock_loan: CreditSide | None


@dataclass(frozen=True)
class LendingDay:
    """대차 하루. 수량 주, 잔고 금액 원."""

    day: date
    executed: int | None
    repaid: int | None
    balance: int | None
    balance_amount: int | None


class ActivityFeed(Protocol):
    """일별 동향 4종 (S12f, D125). 국내만, 최신 먼저(응답 순서)."""

    def program(self, ref: Ref, count: int) -> list[ProgramDay]: ...

    def short_selling(self, ref: Ref, count: int) -> list[ShortDay]: ...

    def credit(self, ref: Ref, count: int) -> list[CreditDay]: ...

    def lending(self, ref: Ref, count: int) -> list[LendingDay]: ...


@dataclass(frozen=True)
class Sector:
    """섹터 한 칸 (S12g, D126). depth 0 대분류 · 1 중분류 · 2 소분류, parent = 상위 섹터 id(대분류 None)."""

    id: str
    name: str
    depth: int
    parent: str | None


@dataclass(frozen=True)
class SectorMember:
    """섹터 구성 종목 한 줄(우리 코드). 시가총액 통화 = 응답 currency(미국도 원화 환산으로 옴)."""

    code: str
    name: str
    market_cap: Decimal | None
    currency: Currency


class SectorFeed(Protocol):
    """섹터 목록·구성 (S12g, D126). 순위·요약·ETF는 없다."""

    def sectors(self) -> list[Sector]: ...

    def members(self, sector_id: str, market: Market) -> list[SectorMember]: ...  # 응답 순서(시가총액 내림차순) 그대로


class DepthFeed(Protocol):
    """호가·최근 체결 (S12e, D124). 주문과 이어지는 것은 없다(D97)."""

    def book(self, ref: Ref) -> Book: ...

    def ticks(self, ref: Ref, count: int) -> list[Tick]: ...  # 최신 먼저(응답 순서)


CAPABILITIES: tuple[type, ...] = (ListingFeed, StockInfoFeed, QuoteFeed, DailyFeed, MinuteFeed, RankingFeed,
                                  InvestorFlowFeed, SessionFeed, LimitsFeed, FxFeed, DepthFeed, ActivityFeed, SectorFeed)


class Provider(Protocol):
    name: str  # 캐시 경로 첫 칸
    owner: str  # 누구 키로 받은 값인가 (D92 본인용). 표 캐시 키에 쓴다

    def connected(self) -> bool: ...  # 키 있음(외부 호출 없이 판단)

    def feeds(self) -> Mapping[type, tuple[object, frozenset[str]]]: ...  # {QuoteFeed: (impl, {"kr","us"})}


# ---- 오류 6종 (S11.arch 5절) ----------------------------------------------------------

class ProviderError(Exception):
    """공급자 실패 전부의 부모. 메시지에 키·토큰을 넣지 않는다."""


class NotConnected(ProviderError):
    """키 없음 — 외부 호출 0."""


class Unsupported(ProviderError):
    """이 기능·범위를 아무도 안 줌(토스 400 unsupported-market·unsupported-symbol 포함)."""


class NotFound(ProviderError):
    """404, 상장폐지."""


class RateLimited(ProviderError):
    def __init__(self, message: str = "rate_limited", retry_after: float = 1.0) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class AuthFailed(ProviderError):
    """재발급 후에도 401·403."""


class Unavailable(ProviderError):
    """네트워크·타임아웃·5xx·모양 틀림."""


ERRORS: tuple[type[ProviderError], ...] = (NotConnected, Unsupported, NotFound, RateLimited, AuthFailed, Unavailable)


# ---- 변환 도우미 (공급자들이 같이 쓴다) ------------------------------------------------

def dec(value: Any) -> Decimal | None:
    """문자열·정수 → Decimal. 없음·NaN·숫자 아님 → None. float는 str()을 거쳐 표시값 그대로."""
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(value if isinstance(value, (str, int, Decimal)) else str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return None if d.is_nan() or d.is_infinite() else d


def need_dec(value: Any, what: str) -> Decimal:
    d = dec(value)
    if d is None:
        raise Unavailable(f"shape: {what}")
    return d


def to_int(value: Any) -> int | None:
    d = dec(value)
    return None if d is None else int(d.to_integral_value())


def aware(text: Any) -> datetime | None:
    """ISO 8601 → UTC aware. 시간대가 없으면 None(추측하지 않음). 빈 값 → None."""
    if not text or not isinstance(text, str):
        return None
    s = text.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"  # 3.10 fromisoformat은 Z를 못 읽음
    try:
        t = datetime.fromisoformat(s)
    except ValueError:
        # 3.10은 소수 초 자릿수가 3·6이 아니면 못 읽는다 → 소수 초를 버리고 다시
        head, dot, rest = s.partition(".")
        if not dot:
            return None
        tz = next((i for i, ch in enumerate(rest) if ch in "+-"), len(rest))
        try:
            t = datetime.fromisoformat(head + rest[tz:])
        except ValueError:
            return None
    if t.tzinfo is None:
        return None
    return t.astimezone(timezone.utc)


def day_of(text: Any) -> date | None:
    if not text or not isinstance(text, str):
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None
