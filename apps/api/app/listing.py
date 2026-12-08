"""종목 목록과 검색 (S7a, D67·D68·D69·D76). 목록을 가져오는 코드는 이 파일 한 곳에만 둔다.

- FdrListing: FinanceDataReader StockListing → data/listings/fdr/{kr|us}.json (덮어쓰기). 낡으면 낡은 것을
  그대로 쓰고 배경에서 갱신한다. 검색 요청은 네트워크를 기다리지 않는다.
- 국내 상장주식수(S9a, D84)는 목록 파일 행의 4번째 칸. `Listed`(검색·찾기 결과)엔 넣지 않고 shares_of()로만 낸다.
  검색 순서·어떤 목록에도 정렬 기준으로 쓰이지 않는다(테스트로 막음).
- FakeListing: fixtures/fake_stocks.json (AUTOTRADE_PRICES=fake). 실제 값 아님.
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
from typing import Any, Callable, Iterable, Literal, Protocol, TypedDict
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

Market = Literal["kr", "us"]
MARKETS: tuple[Market, ...] = ("kr", "us")
Exchange = Literal["KOSPI", "KOSDAQ", "NASDAQ", "NYSE"]

API_DIR = Path(__file__).resolve().parents[1]
DEFAULT_LISTING_DIR = API_DIR / "data" / "listings"
FIXTURE_PATH = API_DIR / "fixtures" / "fake_stocks.json"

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


# ---- FinanceDataReader -------------------------------------------------------

KR_EXCHANGES = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ", "KOSDAQ GLOBAL": "KOSDAQ"}  # KONEX 제외


def kr_rows(records: Iterable[dict[str, Any]]) -> list[Fetched]:
    """StockListing('KRX') 행 → Fetched. 6자리 영숫자 코드, KOSPI·KOSDAQ(GLOBAL 포함)만. `Stocks` = 상장주식수."""
    out: list[Fetched] = []
    seen: set[str] = set()
    for r in records:
        code = str(r.get("Code", "")).strip().upper()
        exchange = KR_EXCHANGES.get(str(r.get("Market", "")).strip())
        name = str(r.get("Name", "")).strip()
        if exchange is None or not name or not CODE_RE["kr"].match(code) or code in seen:
            continue
        seen.add(code)
        out.append({"market": "kr", "exchange": exchange, "code": code, "name": name,  # type: ignore[typeddict-item]
                    "shares": _shares(r.get("Stocks"))})
    return out


def us_rows(by_exchange: Iterable[tuple[Exchange, Iterable[dict[str, Any]]]]) -> list[Listed]:
    """StockListing('NASDAQ'·'NYSE') 행 → Listed. 공백·점 → `-`, 형식 밖 버림, 중복은 먼저 온 것 (D67)."""
    out: list[Listed] = []
    seen: set[str] = set()
    for exchange, records in by_exchange:
        for r in records:
            code = re.sub(r"[ .]+", "-", str(r.get("Symbol", "")).strip().upper())
            name = str(r.get("Name", "")).strip()
            if not name or not CODE_RE["us"].match(code) or code in seen:
                continue
            seen.add(code)
            out.append({"market": "us", "exchange": exchange, "code": code, "name": name})
    return out


def _fdr_listing(market: Market) -> list[Fetched]:
    import FinanceDataReader as fdr  # 지연 import: 앱 시작·테스트에서 pandas를 안 불러옴 (D35)

    if market == "kr":
        return kr_rows(fdr.StockListing("KRX").to_dict("records"))
    return us_rows(
        (ex, fdr.StockListing(ex).to_dict("records")) for ex in ("NASDAQ", "NYSE")  # type: ignore[misc]
    )


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class FdrListing:
    """data/listings/fdr/{market}.json. 신선 = fetched_at의 KST 날짜가 오늘 (D68)."""

    name = "fdr"

    def __init__(
        self,
        cache_dir: Path = DEFAULT_LISTING_DIR,
        fetch: Callable[[Market], list[Fetched]] = _fdr_listing,
        now: Callable[[], datetime] = _now_utc,
        timeout_s: float = LISTING_TIMEOUT_S,
    ) -> None:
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
    """가짜 목록 (D74). fixtures/fake_stocks.json "stocks". 실제 값 아님."""

    name = "fake"

    def __init__(self, fixture_path: Path = FIXTURE_PATH) -> None:
        self.fixture_path = fixture_path

    def rows(self, market: Market) -> list[Listed]:
        data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        return [
            {"market": s["market"], "exchange": s["exchange"], "code": s["code"], "name": s["name"]}
            for s in data["stocks"]
            if s["market"] == market
        ]

    def shares_of(self, market: Market, code: str) -> int | None:
        if market != "kr":
            return None
        data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        stock = next((s for s in data["stocks"] if s["market"] == market and s["code"] == code), None)
        return None if stock is None else _shares(stock.get("shares"))


_FDR_LISTING: FdrListing | None = None


def listing_source() -> ListingSource:
    """FastAPI 의존성. AUTOTRADE_PRICES=fake면 가짜 (D74). 실제 쪽은 앱 하나에 하나(갱신 상태를 메모리에 둔다)."""
    global _FDR_LISTING
    if os.environ.get("AUTOTRADE_PRICES") == "fake":
        return FakeListing()
    if _FDR_LISTING is None:
        _FDR_LISTING = FdrListing()
    return _FDR_LISTING


def start_background_refresh() -> None:
    """앱 시작(lifespan) 때 낡은 목록 갱신을 배경에서 시작. 가짜 모드면 아무것도 안 한다."""
    source = listing_source()
    if isinstance(source, FdrListing):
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
