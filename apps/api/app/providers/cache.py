"""표시용 일봉 파일 캐시 (D71·D76·D79·D113). 어느 공급자인지는 모른다(이름만 경로 첫 칸에 쓴다).

- 파일: data/quotes/{공급자}/{범위}/{코드}.json, 형식 2 `[날짜, 시, 고, 저, 종, 거래량|null]`(D79). 덮어쓰기 허용.
  형식이 다르면 없는 것과 같다. 완성 봉만 쓴다: 마감 기준 전의 오늘 봉(장중 값)은 버린다, fx는 UTC 오늘 봉을 늘 버린다.
- 신선 = fetched_at ≥ 가장 최근 마감 기준(kr 16:00 KST, us 16:30 ET, fx 00:00 UTC). 낡으면 다시 받는다.
- 받기 실패면 낡은 파일 그대로(날짜가 화면에 보이므로 사실), 없으면 Unavailable. 같은 종목 실패 후 60초는 다시 안 부름.
- 외부 호출은 풀 안에서 10초에 끊는다(FDR엔 timeout 인자가 없음, D76). 같은 종목 동시 요청은 한 번만 받는다.
- 범위 = 현지 오늘 − 5년 − 200일 ~ 오늘(D79). 백테스트 캐시(data/prices, write-once D27)와는 폴더·코드를 나눈다.
"""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from .base import DailyFeed, Ohlcv, ProviderError, RateLimited, Ref, Unavailable, dec, to_int
from .config import DATA_DIR

DEFAULT_QUOTE_DIR = DATA_DIR / "quotes"
QUOTE_TIMEOUT_S = 10  # 외부 호출 한 번 (D76)
QUOTE_RETRY_S = 60  # 같은 종목 실패 후 다시 부르지 않는 시간 (D76)
QUOTE_YEARS = 5
QUOTE_EXTRA_DAYS = 200  # 일봉 이동평균 120이 5년 기간 첫날부터 그려지는 여유 (D79)
QUOTE_FORMAT = 2

# 범위 → 마감 기준 (시간대, 시, 분)
CLOSE: dict[str, tuple[Any, int, int]] = {
    "kr": (ZoneInfo("Asia/Seoul"), 16, 0),
    "kr_index": (ZoneInfo("Asia/Seoul"), 16, 0),
    "us": (ZoneInfo("America/New_York"), 16, 30),
    "us_index": (ZoneInfo("America/New_York"), 16, 30),
    "fx": (timezone.utc, 0, 0),  # 환율 봉은 00:00 UTC부터 진행 중 값 → UTC 오늘 봉은 늘 버림
}
ALWAYS_DROP_TODAY = {"fx"}
# 공급자별 마감 기준 (D113 보완, S11c): 토스 국내 일봉은 NXT 애프터마켓(20:00 KST)까지, 미국은 애프터마켓(≈20:00 ET)까지 움직인다
CLOSE_BY_SOURCE: dict[tuple[str, str], tuple[Any, int, int]] = {
    ("toss", "kr"): (ZoneInfo("Asia/Seoul"), 20, 0),
    ("toss", "us"): (ZoneInfo("America/New_York"), 20, 0),
}


def close_of(source: str, scope: str) -> tuple[Any, int, int]:
    return CLOSE_BY_SOURCE.get((source, scope), CLOSE[scope])

_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="quotes")


def _years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 2월 29일
        return day.replace(year=day.year - years, day=28)


def local_today(scope: str, now: datetime) -> date:
    return now.astimezone(CLOSE[scope][0]).date()


def display_since(scope: str, now: datetime) -> date:
    """표시용 일봉 범위의 첫날: 현지 오늘 − 5년 − 200일 (D79)."""
    return _years_before(local_today(scope, now), QUOTE_YEARS) - timedelta(days=QUOTE_EXTRA_DAYS)


def last_cutoff(scope: str, now: datetime, source: str = "") -> datetime:
    """가장 최근 마감 기준 시각 (UTC aware)."""
    tz, hour, minute = close_of(source, scope)
    local = now.astimezone(tz)
    cutoff = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if local < cutoff:
        cutoff -= timedelta(days=1)
    return cutoff.astimezone(timezone.utc)


def _json_num(d: Any) -> int | float:
    return int(d) if d == d.to_integral_value() else float(d)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class DailyFileCache:
    def __init__(self, cache_dir: Path = DEFAULT_QUOTE_DIR, now: Callable[[], datetime] = _now_utc,
                 timeout_s: float = QUOTE_TIMEOUT_S) -> None:
        self.cache_dir = cache_dir
        self.now = now
        self.timeout_s = timeout_s
        self._locks: dict[tuple[str, str, str], threading.Lock] = {}
        self._guard = threading.Lock()
        # 실패 뒤 다시 부르지 않는 끝 시각(monotonic). 일시 429는 Retry-After만큼만 (60초 아님)
        self._failed_until: dict[tuple[str, str, str], float] = {}

    def path(self, source: str, ref: Ref) -> Path:
        return self.cache_dir / source / ref.scope / f"{ref.code}.json"

    def _lock(self, key: tuple[str, str, str]) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    @staticmethod
    def _read(path: Path) -> tuple[datetime, list[Ohlcv]] | None:
        """형식 2 파일만. 옛 형식·깨진 파일은 없는 것과 같다(지우지 않음)."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("format") != QUOTE_FORMAT:
                return None
            fetched_at = datetime.strptime(data["fetched_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            bars = []
            for d, o, h, l, c, v in data["bars"]:
                close = dec(c)
                if close is None:
                    return None
                bars.append(Ohlcv(date.fromisoformat(d), dec(o) or close, dec(h) or close, dec(l) or close, close,
                                  to_int(v)))
            return fetched_at, bars
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def peek(self, source: str, ref: Ref) -> list[Ohlcv] | None:
        """신선한 파일만 읽는다(받지 않음, 외부 호출 0). 없거나 낡으면 None (D134 종목 표 전날 종가)."""
        cached = self._read(self.path(source, ref))
        if cached is None or cached[0] < last_cutoff(ref.scope, self.now(), source):
            return None
        return cached[1]

    def daily(self, source: str, feed: DailyFeed, ref: Ref) -> list[Ohlcv]:
        key = (source, ref.scope, ref.code)
        path = self.path(source, ref)
        with self._lock(key):
            cached = self._read(path)
            now = self.now()
            if cached is not None and cached[0] >= last_cutoff(ref.scope, now, source):
                return cached[1]
            until = self._failed_until.get(key)
            if until is not None and time.monotonic() < until:
                if cached is not None:
                    return cached[1]
                raise Unavailable(f"{ref.code}: recent failure")
            try:
                bars = self._fetch(feed, ref, now, source)
            except ProviderError as e:
                hold = min(e.retry_after, QUOTE_RETRY_S) if isinstance(e, RateLimited) else QUOTE_RETRY_S
                self._failed_until[key] = time.monotonic() + hold
                if cached is not None:
                    return cached[1]
                raise
            self._failed_until.pop(key, None)
            self._write(path, source, ref, now, bars)
            return bars

    def _fetch(self, feed: DailyFeed, ref: Ref, now: datetime, source: str = "") -> list[Ohlcv]:
        tz, hour, minute = close_of(source, ref.scope)
        local = now.astimezone(tz)
        today = local.date()
        future = _POOL.submit(feed.daily, ref, display_since(ref.scope, now))
        try:
            bars = future.result(timeout=self.timeout_s)
        except ProviderError:
            raise
        except Exception as e:  # 타임아웃 포함
            future.cancel()
            raise Unavailable(f"{ref.code}: {type(e).__name__}") from None
        before_close = ref.scope in ALWAYS_DROP_TODAY or (local.hour, local.minute) < (hour, minute)
        # 장중 값이 "종가"로 보이지 않게. 현지 오늘보다 뒤 날짜 봉(미국 데이마켓의 다음 영업일 봉)도 진행 중이라 버린다
        bars = [b for b in bars if b.t < today or (b.t == today and not before_close)]  # type: ignore[operator]
        if not bars:
            raise Unavailable(f"{ref.code}: empty")
        if any(b.close <= 0 for b in bars):
            raise Unavailable(f"{ref.code}: close <= 0")
        return bars

    def _write(self, path: Path, source: str, ref: Ref, now: datetime, bars: list[Ohlcv]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".tmp{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(
            json.dumps(
                {"format": QUOTE_FORMAT, "source": source, "scope": ref.scope, "code": ref.code,
                 "fetched_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "bars": [[b.t.isoformat(), _json_num(b.open), _json_num(b.high), _json_num(b.low),
                           _json_num(b.close), b.volume] for b in bars]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(tmp, path)
