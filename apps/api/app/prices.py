"""백테스트 시세 (D26·D27·D34). 판단에 들어가는 시세는 이 파일 한 곳에서만 가져온다.

- FdrPrices: FinanceDataReader + write-once 파일 캐시(data/prices, D27)
- FakePrices: 가짜 픽스처 (AUTOTRADE_PRICES=fake). 실제 값 아님, 캐시 안 씀
화면 표시용 시세는 app/providers/(S11, D107)로 옮겼다. 둘은 캐시·코드가 섞이지 않는다 (D72·D113).
closes()·bars()는 요청한 종목이 전부 성공해야 반환한다. 하나라도 실패하면 PriceError (부분 결과 없음).

- closes(): 엔진 v1용 종가만. 옛 캐시 `{source}/{market}/…` 그대로 (L1c에서 안 바꿈)
- bars()·fx(): 엔진 v2(L1d)용 시가·종가, 일별 환율 (L1c, 시리즈 표 FX_SERIES D140). 캐시 `{source}/bars/{market}/…`·`{source}/fx/{시리즈}_…`,
  파일에 "format": 2 + 내용 지문(sha256). 읽을 때 지문이 내용과 다르면 거부 — 다시 받아 덮어쓰지 않는다
- daily(): L2(D157·D158)용 시가·종가·거래량 + 준비 기간(lead_from부터). 캐시 `{source}/daily/{market}/…`, 형식 2,
  키에 kind "daily"·fields·lead_from. 범위 검사는 [start, end]만 — lead 쪽은 안 봄(신규 상장 허용).
  bars()·closes()는 옛 실행 재현용으로 그대로 둔다
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

Bar = tuple[str, float]  # ("YYYY-MM-DD", 종가). 날짜 오름차순. 엔진 v1
# ("YYYY-MM-DD", 시가 | None, 종가). 엔진 v2. 시가 None = 그날 시초 체결 없음(거래정지 등, FDR 국내는 0으로 줌)
DayBar = tuple[str, float | None, float]
# ("YYYY-MM-DD", 시가 | None, 종가, 거래량 | None). L2 daily(). 거래량 = 정수 ≥ 0 (0 = 실제 0), 없음·NaN → None
Daily = tuple[str, float | None, float, int | None]
FxBar = tuple[str, float]  # ("YYYY-MM-DD", 환율). 날짜는 출처가 준 그대로. 거래일에 맞추는 규칙은 엔진 (D140)

API_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CACHE_DIR = API_DIR / "data" / "prices"
FIXTURE_PATH = API_DIR / "fixtures" / "fake_prices.json"
FAKE_FX_PATH = API_DIR / "fixtures" / "fake_fx.json"

EDGE_TOLERANCE = timedelta(days=7)  # 첫·마지막 날짜가 기간 끝에서 이보다 멀면 받다 만 것으로 본다
CACHE_FORMAT = 2  # bars()·fx()·daily() 캐시 형식. closes() 옛 파일엔 형식 칸 없음
DAILY_FIELDS = ["open", "close", "volume"]  # daily() 캐시 키·inputs.prices.fields (D157). 고가·저가는 안 받음
# 백테스트 환율 시리즈 (D140). 키 = guardrails/costs.yaml `fx.source` 값 — 값이 바뀌면 코드 변경 없이 따라간다.
# 받는 환율은 이 표만 (외부 호출 대상을 고정, D76 방식). symbol = FDR 심볼, column = 값 열, file = 캐시 파일 이름 앞부분
FX_SERIES: dict[str, dict[str, str]] = {
    # 야후 USD/KRW. 봉이 런던 자정 기준이라 영국 서머타임 동안 날짜가 하루 밀림 (알려진 한계, L1c 실측)
    "fdr": {"symbol": "USD/KRW", "column": "Close", "file": "USD-KRW"},
    # FRED DEXKOUS = 뉴욕 정오 매입률, 뉴욕 영업일 날짜. 미국 공휴일은 빈 값(NaN → 뺌) 또는 전날 값
    "fred_dexkous": {"symbol": "FRED:DEXKOUS", "column": "DEXKOUS", "file": "FRED-DEXKOUS"},
}


class PriceError(Exception):
    """시세 받기 실패 전부."""


class CacheMismatch(PriceError):
    """캐시 파일의 지문·키가 내용과 다름. 덮어쓰지 않고 실행을 거부한다 (D27, L1c)."""


class PriceSource(Protocol):
    name: str

    def closes(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[Bar]]: ...

    def bars(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[DayBar]]: ...

    def fx(self, series: str, start: str, end: str) -> list[FxBar]: ...

    def daily(
        self, market: str, codes: list[str], lead_from: str, start: str, end: str
    ) -> dict[str, list[Daily]]: ...


def fingerprint(rows: list) -> str:
    """캐시 내용 지문. [[날짜, 값…], …]을 공백 없는 JSON으로 → sha256."""
    blob = json.dumps([list(r) for r in rows], separators=(",", ":"))
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def _fdr_fetch(code: str, start: str, end: str, column: str = "Close") -> list[Bar]:
    """FinanceDataReader 일봉 한 열(기본 `Close`). 값이 NaN인 날은 뺀다. 모든 실패는 PriceError."""
    try:
        import FinanceDataReader as fdr  # 지연 import: 앱 시작·테스트에서 pandas를 안 불러옴 (D35)

        # 미국(야후) 소스는 end가 그날을 빼므로 하루 뒤까지 받고 아래에서 end로 자른다
        until = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
        df = fdr.DataReader(code, start, until)
        if df is None or column not in getattr(df, "columns", []):
            raise PriceError(f"{code}: {column} 열 없음")
        bars: list[Bar] = []
        for ts, close in df[column].items():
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


def _fdr_fx_fetch(symbol: str, start: str, end: str) -> list[FxBar]:
    """FX_SERIES 심볼 하나의 일별 값. 열은 표가 정한다 (야후 `Close`, FRED `DEXKOUS`)."""
    column = next((s["column"] for s in FX_SERIES.values() if s["symbol"] == symbol), None)
    if column is None:
        raise PriceError(f"{symbol}: 받지 않는 환율")
    return _fdr_fetch(symbol, start, end, column)


def _check(code: str, bars: list[Bar], start: str, end: str) -> None:
    if not bars:
        raise PriceError(f"{code}: 빈 결과")
    if any(p <= 0 for _, p in bars):
        raise PriceError(f"{code}: 0 이하 종가")
    if date.fromisoformat(bars[0][0]) > date.fromisoformat(start) + EDGE_TOLERANCE:
        raise PriceError(f"{code}: 첫 날짜 {bars[0][0]}가 {start}보다 너무 늦음")
    if date.fromisoformat(bars[-1][0]) < date.fromisoformat(end) - EDGE_TOLERANCE:
        raise PriceError(f"{code}: 마지막 날짜 {bars[-1][0]}가 {end}보다 너무 이름")


def _opt_price(value: Any) -> float | None:
    """시가 한 칸: NaN·0 이하·없음 → None (국내 거래정지 날 FDR이 시가 0을 준다)."""
    if value is None:
        return None
    v = float(value)
    return None if v != v or v <= 0 else v


def _fdr_day_bars(code: str, start: str, end: str) -> list[DayBar]:
    """FinanceDataReader 일봉 `Open`·`Close` (엔진 v2). 종가 NaN인 날은 뺀다. 모든 실패는 PriceError."""
    try:
        import FinanceDataReader as fdr  # 지연 import (D35)

        until = (date.fromisoformat(end) + timedelta(days=1)).isoformat()  # _fdr_fetch와 같은 이유
        df = fdr.DataReader(code, start, until)
        columns = getattr(df, "columns", [])
        if df is None or "Close" not in columns or "Open" not in columns:
            raise PriceError(f"{code}: Open·Close 열 없음")
        opens = dict(df["Open"].items())
        bars: list[DayBar] = []
        for ts, close in df["Close"].items():
            day = ts.strftime("%Y-%m-%d")
            if day < start or day > end or close != close:
                continue
            bars.append((day, _opt_price(opens.get(ts)), float(close)))
    except PriceError:
        raise
    except Exception as e:  # 네트워크·파싱 등
        raise PriceError(f"{code}: {type(e).__name__}: {e}") from None
    _check(code, [(d, c) for d, _, c in bars], start, end)
    return bars


def _opt_volume(value: Any) -> int | None:
    """거래량 한 칸: 없음·NaN·음수 → None, 그 밖은 정수. 0은 0 그대로 (국내 거래정지 날 실제 값, D157)."""
    if value is None:
        return None
    v = float(value)
    return None if v != v or v < 0 else int(v)


def _check_lead(lead_from: str, start: str, end: str) -> None:
    if not date.fromisoformat(lead_from) <= date.fromisoformat(start) <= date.fromisoformat(end):
        raise PriceError(f"기간 순서가 lead_from ≤ start ≤ end가 아님 ({lead_from}, {start}, {end})")


def _fdr_daily(code: str, lead_from: str, start: str, end: str) -> list[Daily]:
    """FinanceDataReader 일봉 `Open`·`Close`·`Volume`을 lead_from부터 (L2, D157·D158). 종가 NaN인 날은 뺀다.

    범위 검사는 [start, end]만: 첫 봉 ≤ start + 7일, 마지막 봉 ≥ end − 7일. lead_from 쪽은 안 봄(신규 상장 허용).
    모든 실패는 PriceError.
    """
    try:
        import FinanceDataReader as fdr  # 지연 import (D35)

        until = (date.fromisoformat(end) + timedelta(days=1)).isoformat()  # _fdr_fetch와 같은 이유 (미국 끝날 누락)
        df = fdr.DataReader(code, lead_from, until)
        columns = getattr(df, "columns", [])
        if df is None or any(c not in columns for c in ("Open", "Close", "Volume")):
            raise PriceError(f"{code}: Open·Close·Volume 열 없음")
        opens = dict(df["Open"].items())
        volumes = dict(df["Volume"].items())
        rows: list[Daily] = []
        for ts, close in df["Close"].items():
            day = ts.strftime("%Y-%m-%d")
            if day < lead_from or day > end or close != close:
                continue
            rows.append((day, _opt_price(opens.get(ts)), float(close), _opt_volume(volumes.get(ts))))
    except PriceError:
        raise
    except Exception as e:  # 네트워크·파싱 등
        raise PriceError(f"{code}: {type(e).__name__}: {e}") from None
    _check(code, [(d, c) for d, _, c, _ in rows], start, end)
    return rows


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_cache(path: Path, key: dict[str, Any]) -> list | None:
    """형식 2 캐시 읽기. 없으면 None. 형식·키·지문 중 하나라도 내용과 다르면 CacheMismatch (덮어쓰지 않음)."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise CacheMismatch(f"{path.name}: 읽기 실패 {type(e).__name__}") from None
    if not isinstance(data, dict) or data.get("format") != CACHE_FORMAT:
        raise CacheMismatch(f"{path.name}: 형식이 {CACHE_FORMAT} 아님")
    for k, v in key.items():
        if data.get(k) != v:
            raise CacheMismatch(f"{path.name}: {k} 다름 ({data.get(k)!r} ≠ {v!r})")
    rows = data.get("bars")
    if not isinstance(rows, list) or data.get("hash") != fingerprint(rows):
        raise CacheMismatch(f"{path.name}: 지문 불일치")
    return rows


def _write_once(path: Path, key: dict[str, Any], rows: list, fetched_at: str) -> None:
    """tmp → 하드링크로 '없을 때만' 만든다. 그 사이 다른 실행이 먼저 썼으면 같은 내용일 때만 통과."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"format": CACHE_FORMAT, **key, "fetched_at": fetched_at, "bars": rows, "hash": fingerprint(rows)}
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    try:
        os.link(tmp, path)  # 이미 있으면 FileExistsError — 덮어쓰지 않는다
    except FileExistsError:
        existing = _read_cache(path, key)
        if existing is None or fingerprint(existing) != payload["hash"]:
            raise CacheMismatch(f"{path.name}: 이미 있는 캐시와 새로 받은 값이 다름") from None
    finally:
        tmp.unlink(missing_ok=True)


class FdrPrices:
    name = "fdr"

    def __init__(
        self,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        fetch: Callable[[str, str, str], list[Bar]] = _fdr_fetch,
        fetch_bars: Callable[[str, str, str], list[DayBar]] = _fdr_day_bars,
        fetch_fx: Callable[[str, str, str], list[FxBar]] = _fdr_fx_fetch,  # (FDR 심볼, start, end)
        fetch_daily: Callable[[str, str, str, str], list[Daily]] = _fdr_daily,  # (code, lead_from, start, end)
    ) -> None:
        self.cache_dir = cache_dir
        self.fetch = fetch
        self.fetch_bars = fetch_bars
        self.fetch_fx = fetch_fx
        self.fetch_daily = fetch_daily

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

    def _bars_file(self, market: str, code: str, start: str, end: str) -> tuple[Path, dict[str, Any]]:
        key = {"source": self.name, "kind": "bars", "market": market, "code": code, "start": start, "end": end}
        return self.cache_dir / self.name / "bars" / market / f"{code}_{start}_{end}.json", key

    def bars(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[DayBar]]:
        """시가·종가 (엔진 v2). closes()와 같은 규칙: 캐시가 이김, 전부 성공한 뒤에만 씀."""
        out: dict[str, list[DayBar]] = {}
        fetched: dict[str, list[DayBar]] = {}
        for code in codes:
            rows = _read_cache(*self._bars_file(market, code, start, end))
            if rows is not None:
                out[code] = [(d, None if o is None else float(o), float(c)) for d, o, c in rows]
                continue
            try:
                got = self.fetch_bars(code, start, end)
            except PriceError:
                raise
            except Exception as e:
                raise PriceError(f"{code}: {type(e).__name__}: {e}") from None
            fetched[code] = out[code] = got

        stamp = _utc_stamp()
        for code, got in fetched.items():
            path, key = self._bars_file(market, code, start, end)
            _write_once(path, key, [[d, o, c] for d, o, c in got], stamp)
        return {code: out[code] for code in codes}

    def _daily_file(
        self, market: str, code: str, lead_from: str, start: str, end: str
    ) -> tuple[Path, dict[str, Any]]:
        key = {"source": self.name, "kind": "daily", "fields": DAILY_FIELDS, "market": market, "code": code,
               "lead_from": lead_from, "start": start, "end": end}
        return self.cache_dir / self.name / "daily" / market / f"{code}_{lead_from}_{start}_{end}.json", key

    def daily(self, market: str, codes: list[str], lead_from: str, start: str, end: str) -> dict[str, list[Daily]]:
        """시가·종가·거래량, lead_from부터 end까지 (L2, D157). bars()와 같은 규칙: 캐시가 이김,
        키·지문이 다르면 CacheMismatch, 전부 성공한 뒤에만 write-once로 씀."""
        _check_lead(lead_from, start, end)
        out: dict[str, list[Daily]] = {}
        fetched: dict[str, list[Daily]] = {}
        for code in codes:
            rows = _read_cache(*self._daily_file(market, code, lead_from, start, end))
            if rows is not None:
                out[code] = [(d, None if o is None else float(o), float(c), None if v is None else int(v))
                             for d, o, c, v in rows]
                continue
            try:
                got = self.fetch_daily(code, lead_from, start, end)
            except PriceError:
                raise
            except Exception as e:
                raise PriceError(f"{code}: {type(e).__name__}: {e}") from None
            fetched[code] = out[code] = got

        stamp = _utc_stamp()
        for code, got in fetched.items():
            path, key = self._daily_file(market, code, lead_from, start, end)
            _write_once(path, key, [[d, o, c, v] for d, o, c, v in got], stamp)
        return {code: out[code] for code in codes}

    def fx(self, series: str, start: str, end: str) -> list[FxBar]:
        """일별 환율 (엔진 v2 원화 환산). series = FX_SERIES 키(가드레일 fx.source). 표에 없으면 받기 없이 PriceError.

        날짜는 출처가 준 그대로 — 거래일에 맞추는 규칙은 엔진 쪽 (D140). 시리즈마다 캐시 경로·키가 달라 안 섞인다.
        """
        if series not in FX_SERIES:
            raise PriceError(f"{series}: 받지 않는 환율 시리즈")
        spec = FX_SERIES[series]
        key = {"source": self.name, "kind": "fx", "series": series, "pair": spec["symbol"], "start": start, "end": end}
        path = self.cache_dir / self.name / "fx" / f"{spec['file']}_{start}_{end}.json"
        rows = _read_cache(path, key)
        if rows is not None:
            return [(d, float(r)) for d, r in rows]
        try:
            got = self.fetch_fx(spec["symbol"], start, end)
        except PriceError:
            raise
        except Exception as e:
            raise PriceError(f"{spec['symbol']}: {type(e).__name__}: {e}") from None
        _write_once(path, key, [[d, r] for d, r in got], _utc_stamp())
        return got


FAKE_VOLUME = 1_000_000  # 가짜 거래량 고정값 (실제 값 아님)


class FakePrices:
    """가짜 시세 (D34). apps/api/fixtures/fake_prices.json — 실제 값 아님. 캐시 읽기·쓰기 없음."""

    name = "fake"

    def __init__(self, fixture_path: Path = FIXTURE_PATH, fx_path: Path = FAKE_FX_PATH) -> None:
        self.fixture_path = fixture_path
        self.fx_path = fx_path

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

    def bars(self, market: str, codes: list[str], start: str, end: str) -> dict[str, list[DayBar]]:
        """가짜 시가 = 픽스처 전날 종가(첫날은 그날 종가). 실제 값 아님. fake_prices.json(S3a 정답)은 그대로 둔다.
        해마다 묶음(맨 위 = 2025, years = 2021~2024, D155)에서 [start, end]에 날짜가 있는 것만 쓴다."""
        data = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        sets = [(data["dates"], data["closes"].get(market, {}))]
        sets += [(y[market]["dates"], y[market]["closes"]) for y in data.get("years", {}).values() if market in y]
        out: dict[str, list[DayBar]] = {code: [] for code in codes}
        for dates, table in sorted(sets, key=lambda st: st[0][0]):
            if not any(start <= d <= end for d in dates):
                continue
            for code in codes:
                if code not in table:
                    raise PriceError(f"{code}: 가짜 픽스처에 없음")
                closes = [float(p) for p in table[code]]
                opens = closes[:1] + closes[:-1]
                out[code] += [(d, o, c) for d, o, c in zip(dates, opens, closes) if start <= d <= end]
        return out

    def daily(self, market: str, codes: list[str], lead_from: str, start: str, end: str) -> dict[str, list[Daily]]:
        """가짜 daily = bars() + 거래량 고정값 FAKE_VOLUME. 실제 값 아님.
        준비 기간 봉 없음(lead_from 무시, [start, end]만) → B는 봉이 모자라 매수 0, A는 정답 그대로 (L2.arch 1절)."""
        _check_lead(lead_from, start, end)
        return {code: [(d, o, c, FAKE_VOLUME) for d, o, c in rows]
                for code, rows in self.bars(market, codes, start, end).items()}

    def fx(self, series: str, start: str, end: str) -> list[FxBar]:
        """가짜 환율 (fixtures/fake_fx.json의 USD/KRW, 맨 위 = 2025 + years). 실제 값 아님.
        시리즈가 FX_SERIES에 있으면 어느 것이든 같은 값 (D140)."""
        if series not in FX_SERIES:
            raise PriceError(f"{series}: 받지 않는 환율 시리즈")
        data = json.loads(self.fx_path.read_text(encoding="utf-8"))
        sets = [data] + list(data.get("years", {}).values())
        rows = [(d, float(r)) for st in sets for d, r in zip(st["dates"], st["rates"]["USD/KRW"])]
        return sorted((d, r) for d, r in rows if start <= d <= end)


def price_source() -> PriceSource:
    """FastAPI 의존성. 요청마다 env를 읽는다 (db_path()와 같은 방식)."""
    return FakePrices() if os.environ.get("AUTOTRADE_PRICES") == "fake" else FdrPrices()
