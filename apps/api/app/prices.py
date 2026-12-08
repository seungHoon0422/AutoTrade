"""시세 공급자 (D26·D27·D34). 시세를 가져오는 코드는 이 파일 한 곳에만 둔다.

- FdrPrices: FinanceDataReader `Close` 열 + write-once 파일 캐시
- FakePrices: 가짜 픽스처 (AUTOTRADE_PRICES=fake). 실제 값 아님, 캐시 안 씀
- QuoteSource (FdrQuotes / FakeQuotes): 종목 화면 표시용 일봉 OHLCV (S7a·S9a, D71·D79). 백테스트에 안 쓴다 (D72)
closes()는 요청한 종목이 전부 성공해야 반환한다. 하나라도 실패하면 PriceError (부분 결과 없음).
"""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Callable, NamedTuple, Protocol
from zoneinfo import ZoneInfo

Bar = tuple[str, float]  # ("YYYY-MM-DD", 종가). 날짜 오름차순

API_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CACHE_DIR = API_DIR / "data" / "prices"
FIXTURE_PATH = API_DIR / "fixtures" / "fake_prices.json"

EDGE_TOLERANCE = timedelta(days=7)  # 첫·마지막 날짜가 기간 끝에서 이보다 멀면 받다 만 것으로 본다


class PriceError(Exception):
    """시세 받기 실패 전부."""


class PriceSource(Protocol):
    name: str

    def closes(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[Bar]]: ...


def _fdr_fetch(code: str, start: str, end: str) -> list[Bar]:
    """FinanceDataReader 일봉 `Close`. 모든 실패는 PriceError."""
    try:
        import FinanceDataReader as fdr  # 지연 import: 앱 시작·테스트에서 pandas를 안 불러옴 (D35)

        # 미국(야후) 소스는 end가 그날을 빼므로 하루 뒤까지 받고 아래에서 end로 자른다
        until = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
        df = fdr.DataReader(code, start, until)
        if df is None or "Close" not in getattr(df, "columns", []):
            raise PriceError(f"{code}: Close 열 없음")
        bars: list[Bar] = []
        for ts, close in df["Close"].items():
            day = ts.strftime("%Y-%m-%d")
            if day < start or day > end or close != close:  # close != close → NaN
                continue
            bars.append((day, float(close)))
    except PriceError:
        raise
    except Exception as e:  # 네트워크·파싱 등
        raise PriceError(f"{code}: {type(e).__name__}: {e}") from None
    _check(code, bars, start, end)
    return bars


def _check(code: str, bars: list[Bar], start: str, end: str) -> None:
    if not bars:
        raise PriceError(f"{code}: 빈 결과")
    if any(p <= 0 for _, p in bars):
        raise PriceError(f"{code}: 0 이하 종가")
    if date.fromisoformat(bars[0][0]) > date.fromisoformat(start) + EDGE_TOLERANCE:
        raise PriceError(f"{code}: 첫 날짜 {bars[0][0]}가 {start}보다 너무 늦음")
    if date.fromisoformat(bars[-1][0]) < date.fromisoformat(end) - EDGE_TOLERANCE:
        raise PriceError(f"{code}: 마지막 날짜 {bars[-1][0]}가 {end}보다 너무 이름")


class FdrPrices:
    name = "fdr"

    def __init__(
        self,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        fetch: Callable[[str, str, str], list[Bar]] = _fdr_fetch,
    ) -> None:
        self.cache_dir = cache_dir
        self.fetch = fetch

    def _path(self, market: str, code: str, start: str, end: str) -> Path:
        return self.cache_dir / self.name / market / f"{code}_{start}_{end}.json"

    def closes(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[Bar]]:
        out: dict[str, list[Bar]] = {}
        fetched: dict[str, list[Bar]] = {}
        for code in codes:
            path = self._path(market, code, start, end)
            if path.exists():  # 캐시가 이긴다 (D27)
                data = json.loads(path.read_text(encoding="utf-8"))
                out[code] = [(d, float(p)) for d, p in data["bars"]]
                continue
            try:
                bars = self.fetch(code, start, end)
            except PriceError:
                raise
            except Exception as e:
                raise PriceError(f"{code}: {type(e).__name__}: {e}") from None
            fetched[code] = out[code] = bars

        # 전부 성공한 뒤에만 새로 받은 종목을 쓴다. 이미 있는 파일은 덮어쓰지 않는다 (write-once)
        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for code, bars in fetched.items():
            path = self._path(market, code, start, end)
            if path.exists():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".tmp{os.getpid()}")
            tmp.write_text(
                json.dumps(
                    {"source": self.name, "market": market, "code": code, "start": start, "end": end,
                     "fetched_at": fetched_at, "bars": [[d, p] for d, p in bars]},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            os.replace(tmp, path)
        return {code: out[code] for code in codes}


class FakePrices:
    """가짜 시세 (D34). apps/api/fixtures/fake_prices.json — 실제 값 아님. 캐시 읽기·쓰기 없음."""

    name = "fake"

    def __init__(self, fixture_path: Path = FIXTURE_PATH) -> None:
        self.fixture_path = fixture_path

    def closes(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[Bar]]:
        data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        table = data["closes"].get(market, {})
        out: dict[str, list[Bar]] = {}
        for code in codes:
            if code not in table:
                raise PriceError(f"{code}: 가짜 픽스처에 없음")
            out[code] = [
                (d, float(p)) for d, p in zip(data["dates"], table[code]) if start <= d <= end
            ]
        return out


def price_source() -> PriceSource:
    """FastAPI 의존성. 요청마다 env를 읽는다 (db_path()와 같은 방식)."""
    return FakePrices() if os.environ.get("AUTOTRADE_PRICES") == "fake" else FdrPrices()


# ---------------------------------------------------------------------------
# 표시용 시세 (S7a·S9a, D71·D73·D74·D76·D79·D80). 종목 화면에만 쓴다. 위의 백테스트 시세와 캐시·클래스를 나눈다:
# 백테스트 캐시는 write-once(D27)라 갱신되는 값과 섞이면 재현이 깨진다.
# ---------------------------------------------------------------------------
DEFAULT_QUOTE_DIR = API_DIR / "data" / "quotes"
STOCKS_FIXTURE_PATH = API_DIR / "fixtures" / "fake_stocks.json"

QUOTE_TIMEOUT_S = 10  # 외부 호출 한 번 (D76)
QUOTE_RETRY_S = 60  # 같은 종목 실패 후 다시 부르지 않는 시간 (D76)
QUOTE_YEARS = 5
QUOTE_EXTRA_DAYS = 200  # 일봉 이동평균 120이 5년 기간 첫날부터 그려지는 여유 (D79)
QUOTE_FORMAT = 2  # 캐시 파일 형식. 다르면(S7a 종가만) 없는 것과 같다 (D79)

# 일봉 한 개: 날짜, 시가, 고가, 저가, 종가, 거래량(없으면 None). 날짜 오름차순
Candle = tuple[str, int | float, int | float, int | float, int | float, int | None]
# 외부에서 받은 그대로의 한 줄(반올림·보정 전): 날짜, 시, 고, 저, 종, 거래량. 없는 값은 None
RawCandle = tuple[str, float | None, float | None, float | None, float, float | None]

# 마감 기준 시각 (D71·D86): 이 시각 전의 오늘 봉은 장중 값이라 버린다.
# fx(환율)는 UTC 날짜 봉이 00:00 UTC부터 진행 중 값으로 들어와서 UTC 오늘 봉은 늘 버린다(끝난 날만)
MARKET_CLOSE = {
    "kr": (ZoneInfo("Asia/Seoul"), 16, 0),
    "us": (ZoneInfo("America/New_York"), 16, 30),
    "fx": (timezone.utc, 0, 0),
}
ALWAYS_DROP_TODAY = {"fx"}

# 외부 호출은 이 풀 안에서만, future.result(timeout)으로 끊는다 (FDR에 timeout 인자가 없음, D76)
_QUOTE_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="quotes")


class Instrument(NamedTuple):
    """표시용 시세 한 종목의 규칙 (D80). 목록을 확인한 코드만 만든다 (D76)."""

    folder: str  # 캐시 하위 폴더 "kr" | "us" | "index"
    code: str  # 우리 코드 = 파일 이름 = 주소
    symbol: str  # FDR에 넘기는 값. 보통 code, 환율만 "USD/KRW"
    close_rule: str  # 마감 기준 "kr" | "us" | "fx"
    decimals: int  # 국내 주식 0, 그 밖 2


class QuoteSource(Protocol):
    name: str

    def daily(self, inst: Instrument) -> list[Candle]: ...


def round_price(decimals: int, value: float | int | str | Decimal) -> int | float:
    """저장할 때 한 번 반올림 (D73·D80): 자릿수는 종목 종류. ROUND_HALF_UP."""
    q = Decimal(1).scaleb(-decimals)
    d = Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP)
    return int(d) if decimals == 0 else float(d)


def candles(raw: list[RawCandle], decimals: int) -> list[Candle]:
    """반올림 + 보정 (D80): 시·고·저가 없거나 0 이하면 종가로, 고 = max, 저 = min.
    거래량 열이 없거나 전 기간 0이면 전부 None, 하루 NaN이면 그날 None."""
    vols = [v for *_, v in raw]
    no_volume = all(v is None or v != v or v == 0 for v in vols)
    out: list[Candle] = []
    for day, o, h, l, c, v in raw:
        close = round_price(decimals, c)
        ohl = [close if x is None or x != x or x <= 0 else round_price(decimals, x) for x in (o, h, l)]
        allv = [*ohl, close]
        vol = None if no_volume or v is None or v != v else int(Decimal(str(v)).quantize(Decimal(1), ROUND_HALF_UP))
        out.append((day, ohl[0], max(allv), min(allv), close, vol))
    return out


def _years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 2월 29일
        return day.replace(year=day.year - years, day=28)


def _fdr_daily(symbol: str, start: str, end: str) -> list[RawCandle]:
    """FinanceDataReader 일봉 Open High Low Close Volume, start~end. 반올림 전 값. 모든 실패는 PriceError.
    `Adj Close`·`Change`는 안 쓴다 (D26)."""
    try:
        import FinanceDataReader as fdr  # 지연 import (D35)

        until = (date.fromisoformat(end) + timedelta(days=1)).isoformat()  # 미국 소스는 end 그날을 뺀다
        df = fdr.DataReader(symbol, start, until)
        cols = list(getattr(df, "columns", []))
        if df is None or "Close" not in cols:
            raise PriceError(f"{symbol}: Close 열 없음")

        def col(name: str) -> list[float | None]:
            return [float(x) for x in df[name]] if name in cols else [None] * len(df)

        rows = zip(df.index, col("Open"), col("High"), col("Low"), col("Close"), col("Volume"))
        out: list[RawCandle] = []
        for ts, o, h, l, c, v in rows:
            day = ts.strftime("%Y-%m-%d")
            if day < start or day > end or c is None or c != c:  # 앞 하루 섞임(야후 시간대)·NaN 자르기
                continue
            out.append((day, o, h, l, c, v))
    except PriceError:
        raise
    except Exception as e:  # 네트워크·파싱 등
        raise PriceError(f"{symbol}: {type(e).__name__}: {e}") from None
    return out


def _last_cutoff(close_rule: str, now: datetime) -> datetime:
    """가장 최근 마감 기준 시각 (UTC aware)."""
    tz, hour, minute = MARKET_CLOSE[close_rule]
    local = now.astimezone(tz)
    cutoff = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if local < cutoff:
        cutoff -= timedelta(days=1)
    return cutoff.astimezone(timezone.utc)


class FdrQuotes:
    """data/quotes/fdr/{folder}/{code}.json, 덮어쓰기 허용 (D71·D79). 목록에 있는 코드로만 부른다 (D76)."""

    name = "fdr"

    def __init__(
        self,
        cache_dir: Path = DEFAULT_QUOTE_DIR,
        fetch: Callable[[str, str, str], list[RawCandle]] = _fdr_daily,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        timeout_s: float = QUOTE_TIMEOUT_S,
    ) -> None:
        self.cache_dir = cache_dir
        self.fetch = fetch
        self.now = now
        self.timeout_s = timeout_s
        self._locks: dict[tuple[str, str], threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._failed_at: dict[tuple[str, str], float] = {}

    def _path(self, inst: Instrument) -> Path:
        return self.cache_dir / self.name / inst.folder / f"{inst.code}.json"

    def _lock(self, key: tuple[str, str]) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(key, threading.Lock())

    @staticmethod
    def _read(path: Path) -> tuple[datetime, list[Candle]] | None:
        """형식 2 파일만. 옛 형식(종가만)·깨진 파일은 없는 것과 같다 (D79). 지우지 않는다."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("format") != QUOTE_FORMAT:
                return None
            fetched_at = datetime.strptime(data["fetched_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            return fetched_at, [(d, o, h, l, c, v) for d, o, h, l, c, v in data["bars"]]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def daily(self, inst: Instrument) -> list[Candle]:
        key = (inst.folder, inst.code)
        path = self._path(inst)
        with self._lock(key):  # 같은 종목 동시 요청은 한 번만 받는다
            cached = self._read(path)
            now = self.now()
            if cached is not None and cached[0] >= _last_cutoff(inst.close_rule, now):
                return cached[1]
            failed = self._failed_at.get(key)
            if failed is not None and time.monotonic() - failed < QUOTE_RETRY_S:
                if cached is not None:
                    return cached[1]
                raise PriceError(f"{inst.code}: 최근 실패, 잠시 뒤 다시")
            try:
                bars = self._fetch(inst, now)
            except PriceError:
                self._failed_at[key] = time.monotonic()
                if cached is not None:  # 낡은 파일 그대로 (날짜가 화면에 보이므로 사실)
                    return cached[1]
                raise
            self._failed_at.pop(key, None)
            self._write(path, inst, now, bars)
            return bars

    def _fetch(self, inst: Instrument, now: datetime) -> list[Candle]:
        tz, hour, minute = MARKET_CLOSE[inst.close_rule]
        local = now.astimezone(tz)
        today = local.date()
        start = (_years_before(today, QUOTE_YEARS) - timedelta(days=QUOTE_EXTRA_DAYS)).isoformat()
        future = _QUOTE_POOL.submit(self.fetch, inst.symbol, start, today.isoformat())
        try:
            raw = future.result(timeout=self.timeout_s)
        except PriceError:
            raise
        except Exception as e:  # 타임아웃 포함
            future.cancel()
            raise PriceError(f"{inst.code}: {type(e).__name__}: {e}") from None
        before_close = inst.close_rule in ALWAYS_DROP_TODAY or (local.hour, local.minute) < (hour, minute)
        if before_close:  # 장중 값이 "종가"로 보이지 않게
            raw = [r for r in raw if r[0] != today.isoformat()]
        if not raw:
            raise PriceError(f"{inst.code}: 빈 결과")
        bars = candles(raw, inst.decimals)
        if any(b[4] <= 0 for b in bars):
            raise PriceError(f"{inst.code}: 0 이하 종가")
        return bars

    def _write(self, path: Path, inst: Instrument, now: datetime, bars: list[Candle]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".tmp{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(
            json.dumps(
                {"format": QUOTE_FORMAT, "source": self.name, "folder": inst.folder, "code": inst.code,
                 "fetched_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "bars": [list(b) for b in bars]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(tmp, path)


class FakeQuotes:
    """가짜 표시용 시세 (D74·D88). fixtures/fake_stocks.json의 공식. 실제 값 아님. 캐시·네트워크 없음.
    종가 c_i = base + step × |((i+phase) mod 40) − 20|, 시가 = c_(i−1)(첫날 c_0),
    고가·저가 = max·min(시, 종) ± step, 거래량 = volume × (1 + ((i+phase) mod 5)) (volume 없으면 None)."""

    name = "fake"
    DAYS = 1320

    def __init__(self, fixture_path: Path = STOCKS_FIXTURE_PATH) -> None:
        self.fixture_path = fixture_path

    @classmethod
    def dates(cls, end: str) -> list[str]:
        """end에서 거꾸로 평일(월~금) DAYS개, 오름차순. 휴일 없음."""
        out: list[str] = []
        day = date.fromisoformat(end)
        while len(out) < cls.DAYS:
            if day.weekday() < 5:
                out.append(day.isoformat())
            day -= timedelta(days=1)
        return out[::-1]

    def daily(self, inst: Instrument) -> list[Candle]:
        data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        if inst.folder == "index":  # 지수·환율 (S9b, D88). 칸마다 끝 날짜가 다를 수 있음
            stock = next((s for s in data["indices"] if s["code"] == inst.code), None)
        else:
            stock = next((s for s in data["stocks"] if s["market"] == inst.folder and s["code"] == inst.code), None)
        if stock is None or "quote" not in stock:
            raise PriceError(f"{inst.code}: 가짜 시세 없음")
        q = stock["quote"]
        base, step, phase = Decimal(str(q["base"])), Decimal(str(q["step"])), int(q["phase"])
        volume = q.get("volume")
        out: list[Candle] = []
        prev: Decimal | None = None
        for i, day in enumerate(self.dates(stock.get("end", data["end"]))):
            c = base + step * abs((i + phase) % 40 - 20)
            o = c if prev is None else prev
            vol = None if volume is None else int(volume) * (1 + (i + phase) % 5)
            out.append((day, round_price(inst.decimals, o), round_price(inst.decimals, max(o, c) + step),
                        round_price(inst.decimals, min(o, c) - step), round_price(inst.decimals, c), vol))
            prev = c
        return out


_FDR_QUOTES: FdrQuotes | None = None


def quote_source() -> QuoteSource:
    """FastAPI 의존성. AUTOTRADE_PRICES=fake 하나로 price_source()와 같이 전환 (D74).
    실제 쪽은 앱 하나에 하나(종목별 Lock·실패 시각을 메모리에 둔다)."""
    global _FDR_QUOTES
    if os.environ.get("AUTOTRADE_PRICES") == "fake":
        return FakeQuotes()
    if _FDR_QUOTES is None:
        _FDR_QUOTES = FdrQuotes()
    return _FDR_QUOTES
