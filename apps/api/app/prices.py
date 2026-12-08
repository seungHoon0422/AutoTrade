"""백테스트 시세 (D26·D27·D34). 판단에 들어가는 시세는 이 파일 한 곳에서만 가져온다.

- FdrPrices: FinanceDataReader `Close` 열 + write-once 파일 캐시(data/prices, D27)
- FakePrices: 가짜 픽스처 (AUTOTRADE_PRICES=fake). 실제 값 아님, 캐시 안 씀
화면 표시용 시세는 app/providers/(S11, D107)로 옮겼다. 둘은 캐시·코드가 섞이지 않는다 (D72·D113).
closes()는 요청한 종목이 전부 성공해야 반환한다. 하나라도 실패하면 PriceError (부분 결과 없음).
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Protocol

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
