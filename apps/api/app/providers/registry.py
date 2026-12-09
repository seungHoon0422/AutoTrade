"""구성 (D111): (기능, 범위) → 공급자 이름들. 목록에서 **연결된(키 있는) 첫 공급자 하나**만, 오류 때 다음으로 안 넘어감.

- AUTOTRADE_PRICES=fake → 전부 가짜(D74). 아니면 MARKET_DATA_PROVIDER(toss|fdr, 모르는 값이면 시작 실패).
- 경로표에 없는 (기능, 범위)는 (주 공급자,) 하나. 주 공급자가 fdr이면 토스는 아예 안 올린다.
- S11c·S11e·S11f: 일봉(국내·미국·국내 지수)과 목록은 토스 먼저, 키가 없으면 FDR(D106). 미국 지수·환율 봉은 FDR만.
- 오늘 봉(진행 중 포함)은 파일에 안 쓰고 메모리 10초(recent_daily, D113). 현재가를 주는 출처일 때만 차트 끝에 붙인다.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping, TypeVar

from . import config
from .base import DailyFeed, ListingFeed, NotConnected, Ohlcv, Provider, ProviderError, QuoteFeed, Ref, Unsupported
from .cache import DailyFileCache, display_since, local_today

F = TypeVar("F")

ROUTES: dict[tuple[type, str], tuple[str, ...]] = {
    (DailyFeed, "kr"): ("toss", "fdr"),  # S11c: 토스 수정주가 일봉, 키 없으면 FDR
    (DailyFeed, "us"): ("toss", "fdr"),
    (DailyFeed, "kr_index"): ("toss", "fdr"),  # S11e
    (DailyFeed, "us_index"): ("fdr",),  # 토스에 미국 지수 없음 (D106)
    (DailyFeed, "fx"): ("fdr",),  # 토스에 환율 봉 없음 (D106)
    (ListingFeed, "kr"): ("toss", "fdr"),  # S11f: 토스 목록(한글 이름), 키 없으면 FDR
    (ListingFeed, "us"): ("toss", "fdr"),
}
RECENT_TTL_S = 10.0  # 오늘 봉·최근 봉 메모리 (S11.arch 7절 "장중 10초")
RECENT_DAYS = 12  # 최근 봉 범위: 전 거래일 종가를 찾을 만큼


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Registry:
    def __init__(self, providers: Mapping[str, Provider], primary: str,
                 routes: Mapping[tuple[type, str], tuple[str, ...]] | None = None,
                 daily_cache: DailyFileCache | None = None, now: Callable[[], datetime] = _now_utc) -> None:
        if primary not in providers:
            raise ValueError("primary provider missing")
        self.providers = dict(providers)
        self.primary = primary
        self.routes = dict(ROUTES if routes is None else routes)
        self.daily_cache = daily_cache
        self.now = now
        self._recent: dict[tuple[str, Ref], tuple[float, list[Ohlcv]]] = {}

    def _offers(self, name: str, cap: type, scope: str) -> object | None:
        got = self.providers[name].feeds().get(cap)
        return got[0] if got is not None and scope in got[1] else None

    def get(self, cap: type[F], scope: str) -> tuple[str, F]:
        """(출처 이름, 구현). 아무도 안 줌 → Unsupported, 주는 곳이 있지만 키가 없음 → NotConnected(외부 호출 0)."""
        names = [n for n in self.routes.get((cap, scope), (self.primary,)) if n in self.providers]
        offering = [(n, impl) for n in names if (impl := self._offers(n, cap, scope)) is not None]
        if not offering:
            raise Unsupported(f"{cap.__name__}/{scope}")
        for name, impl in offering:
            if self.providers[name].connected():
                return name, impl  # type: ignore[return-value]
        raise NotConnected(f"{cap.__name__}/{scope}")

    def of(self, name: str, cap: type[F], scope: str) -> F:
        """정해진 출처에서 다른 기능 하나(한 화면 안에서 출처를 섞지 않게, D111)."""
        if name not in self.providers:
            raise Unsupported(name)
        impl = self._offers(name, cap, scope)
        if impl is None:
            raise Unsupported(f"{name}:{cap.__name__}/{scope}")
        if not self.providers[name].connected():
            raise NotConnected(name)
        return impl  # type: ignore[return-value]

    @property
    def writes_files(self) -> bool:
        """파일 캐시를 쓰는 구성인가. 가짜 모드 = False(실제 데이터 폴더에 아무것도 안 씀)."""
        return self.daily_cache is not None

    def owner(self, name: str) -> str:
        return self.providers[name].owner

    def live(self, name: str, scope: str) -> bool:
        """이 출처가 이 범위의 현재가를 주는가(= 오늘 진행 중 봉을 붙일 수 있는 출처). FDR = False."""
        return self._offers(name, QuoteFeed, scope) is not None

    def recent_daily(self, ref: Ref) -> tuple[str, list[Ohlcv]]:
        """최근 일봉(오늘 진행 중 봉 포함, 오름차순). 메모리 10초, 파일에 안 씀 (D113)."""
        name, feed = self.get(DailyFeed, ref.scope)
        key = (name, ref)
        hit = self._recent.get(key)
        if hit is not None and time.monotonic() - hit[0] < RECENT_TTL_S:
            return name, hit[1]
        since = local_today(ref.scope, self.now()) - timedelta(days=RECENT_DAYS)
        bars = feed.daily(ref, since)
        self._recent[key] = (time.monotonic(), bars)
        return name, bars

    def fresh_daily(self, ref: Ref) -> tuple[str, list[Ohlcv] | None]:
        """완성 일봉 파일 캐시가 신선하면 그 봉(외부 호출 0), 아니면 None. 가짜 모드(파일 없음)도 None (D134)."""
        name, _ = self.get(DailyFeed, ref.scope)
        if self.daily_cache is None:
            return name, None
        return name, self.daily_cache.peek(name, ref)

    def display_daily(self, ref: Ref, with_today: bool = False) -> tuple[str, list[Ohlcv]]:
        """표시용 일봉(오름차순). 파일 캐시가 있으면 거친다(완성 봉만, 가짜 모드는 없음).
        with_today: 현재가를 주는 출처면 캐시 뒤에 오늘 봉(진행 중 포함)을 메모리에서 붙인다(S11c). 실패하면 완성 봉까지만."""
        name, feed = self.get(DailyFeed, ref.scope)
        if self.daily_cache is None:
            return name, feed.daily(ref, display_since(ref.scope, self.now()))
        bars = self.daily_cache.daily(name, feed, ref)
        if with_today and self.live(name, ref.scope):
            try:
                _, recent = self.recent_daily(ref)
            except ProviderError:
                return name, bars
            last = bars[-1].t if bars else None
            bars = bars + [b for b in recent if last is None or b.t > last]  # type: ignore[operator]
        return name, bars


# ---- 앱 하나에 하나 (FastAPI 의존성) -------------------------------------------------------

_LOCK = threading.Lock()
_BUILT: dict[tuple[Any, ...], Registry] = {}
_DAILY_CACHE: DailyFileCache | None = None


def _build(key: tuple[Any, ...]) -> Registry:
    from .fdr import FdrProvider  # 공급자 import는 여기(구성)에서만
    from .toss import TossProvider, base_url, credentials

    global _DAILY_CACHE
    if key[0] == "fake":
        from .fake import FakeProvider

        fake = FakeProvider(session=key[1])
        return Registry({"fake": fake}, "fake", routes={}, now=fake.now)
    if _DAILY_CACHE is None:
        _DAILY_CACHE = DailyFileCache()
    providers: dict[str, Provider] = {"fdr": FdrProvider()}
    if key[0] == "toss":
        providers["toss"] = TossProvider(credentials(), base_url())
    return Registry(providers, key[0], daily_cache=_DAILY_CACHE)


def get_registry() -> Registry:
    """요청마다 설정을 읽는다(키를 넣거나 빼면 다음 요청부터). 같은 설정이면 같은 객체(토큰·한도를 메모리에 둔다)."""
    if config.fake_mode():
        key: tuple[Any, ...] = ("fake", config.fake_session())
    else:
        primary = config.market_data_provider()
        if primary == "toss":
            from .toss import base_url, credentials

            creds = credentials()
            key = ("toss", base_url(), creds[0] if creds else None, hash(creds[1]) if creds else None)
        else:
            key = (primary,)
    with _LOCK:
        reg = _BUILT.get(key)
        if reg is None:
            reg = _BUILT[key] = _build(key)
        return reg


def check_config() -> None:
    """앱 시작 때 한 번: 모르는 공급자·허용 밖 주소·가짜 아닌 모드의 가짜 장 중 스위치면 ConfigError로 시작을 막는다
    (D111·D114·D127). 외부 호출 0."""
    config.fake_session()
    get_registry()


def reset() -> None:
    """테스트용: 만든 구성을 버린다."""
    global _DAILY_CACHE
    with _LOCK:
        _BUILT.clear()
        _DAILY_CACHE = None
