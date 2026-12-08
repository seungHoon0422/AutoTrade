"""구성 (D111): (기능, 범위) → 공급자 이름들. 목록에서 **연결된(키 있는) 첫 공급자 하나**만, 오류 때 다음으로 안 넘어감.

- AUTOTRADE_PRICES=fake → 전부 가짜(D74). 아니면 MARKET_DATA_PROVIDER(toss|fdr, 모르는 값이면 시작 실패).
- 경로표에 없는 (기능, 범위)는 (주 공급자,) 하나. 주 공급자가 fdr이면 토스는 아예 안 올린다.
- 단계적 전환: 화면 출처가 바뀌는 칸(차트 일봉·지수 봉·목록)은 그 화면 스텝에서 토스를 앞에 넣는다(S11.arch 9·10절).
  지금은 FDR 그대로 → 키가 들어와도 차트·목록 화면은 전과 같다. 표(순위)만 토스(S10b 그대로).
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, TypeVar

from . import config
from .base import DailyFeed, ListingFeed, NotConnected, Ohlcv, Provider, Ref, Unsupported
from .cache import DailyFileCache, display_since

F = TypeVar("F")

ROUTES: dict[tuple[type, str], tuple[str, ...]] = {
    (DailyFeed, "kr"): ("fdr",),  # S11c → ("toss", "fdr")
    (DailyFeed, "us"): ("fdr",),  # S11c → ("toss", "fdr")
    (DailyFeed, "kr_index"): ("fdr",),  # S11e → ("toss", "fdr")
    (DailyFeed, "us_index"): ("fdr",),  # 토스에 미국 지수 없음 (D106)
    (DailyFeed, "fx"): ("fdr",),  # 토스에 환율 봉 없음 (D106)
    (ListingFeed, "kr"): ("fdr",),  # S11f → ("toss", "fdr")
    (ListingFeed, "us"): ("fdr",),  # S11f → ("toss", "fdr")
}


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

    def display_daily(self, ref: Ref) -> tuple[str, list[Ohlcv]]:
        """표시용 일봉(완성 봉만, 오름차순). 파일 캐시가 있으면 거친다(가짜 모드는 없음)."""
        name, feed = self.get(DailyFeed, ref.scope)
        if self.daily_cache is not None:
            return name, self.daily_cache.daily(name, feed, ref)
        return name, feed.daily(ref, display_since(ref.scope, self.now()))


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

        fake = FakeProvider()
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
        key: tuple[Any, ...] = ("fake",)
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
    """앱 시작 때 한 번: 모르는 공급자·허용 밖 주소면 ConfigError로 시작을 막는다 (D111·D114). 외부 호출 0."""
    get_registry()


def reset() -> None:
    """테스트용: 만든 구성을 버린다."""
    global _DAILY_CACHE
    with _LOCK:
        _BUILT.clear()
        _DAILY_CACHE = None
