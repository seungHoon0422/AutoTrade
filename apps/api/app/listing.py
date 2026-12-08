"""종목 목록과 검색 (S7a·S11, D67·D68·D69·D76·D84). 목록 파일 캐시와 검색은 이 파일 한 곳에 둔다.

- 받기는 공급자 ListingFeed(경로표가 고름, D111): 지금은 FDR(providers/fdr/listing.py). S11f에서 토스 → FDR 대체.
- FileListing: data/listings/{공급자}/{kr|us}.json (덮어쓰기). 낡으면 낡은 것을 그대로 쓰고 배경에서 갱신한다.
  검색 요청은 네트워크를 기다리지 않는다.
- 국내 상장주식수(S9a, D84)는 목록 파일 행의 4번째 칸. `Listed`(검색·찾기 결과)엔 넣지 않고 shares_of()로만 낸다.
  검색 순서·어떤 목록에도 정렬 기준으로 쓰이지 않는다(테스트로 막음).
- FakeListing: 가짜 공급자 목록(fixtures/fake_stocks.json, AUTOTRADE_PRICES=fake). 실제 값 아님.
목록은 백테스트 입력이 아니다. 판단 코드(backtest·runs·proposer·proposals·versions·guardrails)는
이 모듈을 import하지 않는다 (D72).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal, Protocol, TypedDict
from zoneinfo import ZoneInfo

from .providers import config
from .providers.base import ListingFeed, StockBrief
from .providers.registry import get_registry

log = logging.getLogger(__name__)

Market = Literal["kr", "us"]
MARKETS: tuple[Market, ...] = ("kr", "us")
Exchange = Literal["KOSPI", "KOSDAQ", "NASDAQ", "NYSE"]

DEFAULT_LISTING_DIR = config.DATA_DIR / "listings"

CODE_RE: dict[str, re.Pattern[str]] = {
    "kr": re.compile(r"^[0-9A-Z]{6}$"),
    "us": re.compile(r"^[A-Z]{1,5}(-[A-Z])?$"),
}
MIN_ROWS = {"kr": 2000, "us": 5000}  # 잘린 목록이 덮어쓰지 않게 (D68)
LISTING_TIMEOUT_S = 60
LISTING_RETRY_S = 600  # 실패 후 10분 대기
SEARCH_LIMIT = 20
KST = ZoneInfo("Asia/Seoul")

# 목록 외부 호출은 이 풀(1개) 안에서만, 60초에 끊는다 (D76)
_LISTING_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="listing")


class Listed(TypedDict):
    market: Market
    exchange: Exchange
    code: str
    name: str


class Fetched(Listed, total=False):
    """외부에서 받은 목록 한 줄. 국내만 상장주식수가 붙어 온다(저장용, Listed로 내보내지 않음)."""

    shares: int | None


LISTING_FORMAT = 2  # 목록 파일 형식. 다르면(S7a, 상장주식수 칸 없음) 행은 쓰고 낡은 것으로 본다 (D84)


class ListingUnavailable(Exception):
    """그 시장 목록 파일이 아예 없음 → 503 listing_unavailable."""


class ListingSource(Protocol):
    name: str

    def rows(self, market: Market) -> list[Listed]: ...

    def shares_of(self, market: Market, code: str) -> int | None: ...


def _shares(value: Any) -> int | None:
    """상장주식수: 숫자가 아니거나 0 이하·NaN → None."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if n != n or n <= 0:
        return None
    return int(n)


def fetched(brief: StockBrief) -> "Fetched":
    """공급자 목록 한 줄 → 파일 한 줄. 상장주식수는 국내만(D84)."""
    return {"market": brief.ref.scope, "exchange": brief.segment, "code": brief.ref.code,  # type: ignore[typeddict-item]
            "name": brief.name, "shares": brief.shares if brief.ref.scope == "kr" else None}


def feed_fetch(feed: ListingFeed) -> Callable[[Market], list[Fetched]]:
    """ListingFeed → FileListing.fetch. 우리 코드 형식(CODE_RE) 밖 줄은 버린다(D67·D76)."""

    def fetch(market: Market) -> list[Fetched]:
        return [fetched(b) for b in feed.universe(market) if CODE_RE[market].match(b.ref.code)]

    return fetch


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class FileListing:
    """data/listings/{name}/{market}.json. 신선 = fetched_at의 KST 날짜가 오늘 (D68). name = 받은 공급자."""

    def __init__(
        self,
        cache_dir: Path = DEFAULT_LISTING_DIR,
        fetch: Callable[[Market], list[Fetched]] | None = None,
        now: Callable[[], datetime] = _now_utc,
        timeout_s: float = LISTING_TIMEOUT_S,
        name: str = "fdr",
    ) -> None:
        if fetch is None:
            from .providers.fdr.listing import FdrUniverse

            fetch = feed_fetch(FdrUniverse())
        self.name = name
        self.cache_dir = cache_dir
        self.fetch = fetch
        self.now = now
        self.timeout_s = timeout_s
        self._guard = threading.Lock()
        self._running: set[str] = set()
        self._failed_at: dict[str, float] = {}
        # market → (mtime_ns, fetched_at, 형식이 맞나, rows, 코드 → 상장주식수)
        self._mem: dict[str, tuple[int, str, bool, list[Listed], dict[str, int]]] = {}

    def _path(self, market: Market) -> Path:
        return self.cache_dir / self.name / f"{market}.json"

    def _load(self, market: Market) -> tuple[str, bool, list[Listed], dict[str, int]] | None:
        """(fetched_at, 형식이 맞나, 행, 상장주식수). 옛 형식(칸 3개)은 행만 쓰고 상장주식수는 비움 (D84)."""
        path = self._path(market)
        try:
            mtime = path.stat().st_mtime_ns
        except OSError:
            return None
        hit = self._mem.get(market)
        if hit is not None and hit[0] == mtime:
            return hit[1:]
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            current = data.get("format") == LISTING_FORMAT
            rows: list[Listed] = []
            shares: dict[str, int] = {}
            for row in data["rows"]:
                code, name, ex = row[0], row[1], row[2]
                rows.append({"market": market, "exchange": ex, "code": code, "name": name})  # type: ignore[typeddict-item]
                n = _shares(row[3]) if current and len(row) > 3 else None
                if n is not None:
                    shares[code] = n
            fetched_at = str(data["fetched_at"])
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            return None
        self._mem[market] = (mtime, fetched_at, current, rows, shares)
        return fetched_at, current, rows, shares

    def _fresh(self, fetched_at: str) -> bool:
        try:
            got = datetime.strptime(fetched_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            return False
        return got.astimezone(KST).date() == self.now().astimezone(KST).date()

    def _ok(self, loaded: tuple[str, bool, list[Listed], dict[str, int]] | None) -> bool:
        return loaded is not None and loaded[1] and self._fresh(loaded[0])

    def rows(self, market: Market) -> list[Listed]:
        loaded = self._load(market)
        if not self._ok(loaded):
            self.refresh_if_stale(market)  # 배경에서. 기다리지 않는다
        if loaded is None:
            raise ListingUnavailable(market)
        return loaded[2]

    def shares_of(self, market: Market, code: str) -> int | None:
        """국내 상장주식수, 없으면 None. 한 종목 화면에서만 부른다 (D84). ListingUnavailable."""
        if market != "kr":
            return None
        loaded = self._load(market)
        if loaded is None:
            raise ListingUnavailable(market)
        return loaded[3].get(code)

    def refresh_if_stale(self, market: Market) -> threading.Thread | None:
        """낡았거나 없으면 배경 갱신을 시작한다. 시장별 동시 1개, 실패 후 10분 대기. 시작한 스레드(없으면 None)."""
        with self._guard:
            if market in self._running:
                return None
            failed = self._failed_at.get(market)
            if failed is not None and time.monotonic() - failed < LISTING_RETRY_S:
                return None
            if self._ok(self._load(market)):
                return None
            self._running.add(market)
        t = threading.Thread(target=self._refresh, args=(market,), name=f"listing-{market}", daemon=True)
        t.start()
        return t

    def _refresh(self, market: Market) -> None:
        try:
            future = _LISTING_POOL.submit(self.fetch, market)
            rows = future.result(timeout=self.timeout_s)
            if len(rows) < MIN_ROWS[market]:
                raise ValueError(f"{market}: 행 {len(rows)}개 < 하한 {MIN_ROWS[market]}")
            self._write(market, rows)
            with self._guard:
                self._failed_at.pop(market, None)
        except Exception:  # 타임아웃·네트워크·하한 미달 → 낡은 파일 그대로
            log.exception("listing refresh failed (%s)", market)
            with self._guard:
                self._failed_at[market] = time.monotonic()
        finally:
            with self._guard:
                self._running.discard(market)

    def _write(self, market: Market, rows: list[Fetched]) -> None:
        path = self._path(market)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(
            json.dumps(
                {"format": LISTING_FORMAT, "source": self.name, "market": market,
                 "fetched_at": self.now().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "rows": [[r["code"], r["name"], r["exchange"], r.get("shares")] for r in rows]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(tmp, path)


class FakeListing:
    """가짜 목록 (D74). 가짜 공급자 ListingFeed(fixtures/fake_stocks.json "stocks"). 실제 값 아님. 파일 안 씀."""

    name = "fake"

    def __init__(self, feed: ListingFeed | None = None) -> None:
        if feed is None:
            from .providers.fake import FakeFeeds

            feed = FakeFeeds()
        self.feed = feed

    def rows(self, market: Market) -> list[Listed]:
        return [{"market": market, "exchange": b.segment, "code": b.ref.code, "name": b.name}  # type: ignore[typeddict-item]
                for b in self.feed.universe(market)]

    def shares_of(self, market: Market, code: str) -> int | None:
        if market != "kr":
            return None
        brief = next((b for b in self.feed.universe(market) if b.ref.code == code), None)
        return None if brief is None else _shares(brief.shares)


_FILE_LISTINGS: dict[str, FileListing] = {}
_FILE_GUARD = threading.Lock()


def listing_source() -> ListingSource:
    """FastAPI 의존성. AUTOTRADE_PRICES=fake면 가짜 (D74). 실제 쪽은 경로표의 목록 공급자 하나에 하나
    (갱신 상태를 메모리에 둔다). 키가 없거나 아무도 안 주면 ProviderError."""
    if config.fake_mode():
        return FakeListing()
    name, feed = get_registry().get(ListingFeed, "kr")
    with _FILE_GUARD:
        src = _FILE_LISTINGS.get(name)
        if src is None:
            src = _FILE_LISTINGS[name] = FileListing(fetch=feed_fetch(feed), name=name)
        return src


def start_background_refresh() -> None:
    """앱 시작(lifespan) 때 낡은 목록 갱신을 배경에서 시작. 가짜 모드면 아무것도 안 한다."""
    source = listing_source()
    if isinstance(source, FileListing):
        for market in MARKETS:
            source.refresh_if_stale(market)


# ---- 검색 (D69) --------------------------------------------------------------

_STRIP = re.compile(r"[\s.\-]+")


def normalize(text: str) -> str:
    """NFKC + casefold + 공백·`.`·`-` 제거."""
    return _STRIP.sub("", unicodedata.normalize("NFKC", text).casefold())


def _tier(q: str, code: str, name: str) -> int | None:
    if code == q:
        return 0
    if code.startswith(q):
        return 1
    if name == q:
        return 2
    if name.startswith(q):
        return 3
    if q in name:
        return 4
    return None


def search(source: ListingSource, q: str, limit: int = SEARCH_LIMIT) -> list[Listed]:
    """순서 = 코드 일치 → 코드 앞부분 → 이름 일치 → 이름 앞부분 → 이름 포함, 같은 칸은 이름 길이 → 코드.
    인기·규모는 끼지 않는다 (D46·D69). q는 메모리 비교에만 쓴다 (D76). ListingUnavailable."""
    nq = normalize(q)
    if not nq:
        return []
    hits: list[tuple[int, int, str, Listed]] = []
    for market in MARKETS:
        for row in source.rows(market):
            tier = _tier(nq, normalize(row["code"]), normalize(row["name"]))
            if tier is not None:
                hits.append((tier, len(row["name"]), row["code"], row))
    hits.sort(key=lambda h: h[:3])
    return [h[3] for h in hits[:limit]]


def find(source: ListingSource, market: Market, code: str) -> Listed | None:
    """목록에 있는 그 종목, 없으면 None. ListingUnavailable."""
    return next((r for r in source.rows(market) if r["code"] == code), None)
