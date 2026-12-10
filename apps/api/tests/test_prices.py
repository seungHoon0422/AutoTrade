"""시세 공급자 검증 — docs/steps/S3a.arch.md 10절 케이스 8~10, L2a daily() (L2.arch.md 1절). 네트워크 없음."""
import json
import sys
import types

import pytest

from app import prices
from app.prices import CacheMismatch, FakePrices, FdrPrices, PriceError, fingerprint

START, END = "2025-01-02", "2025-12-31"
BARS = [("2025-01-02", 100.0), ("2025-12-30", 110.0)]


def _files(root):
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []


def test_second_call_uses_cache(tmp_path):
    calls = []

    def fetch(code, start, end):
        calls.append(code)
        return BARS

    src = FdrPrices(tmp_path / "prices", fetch=fetch)
    first = src.closes("us", ["AAPL", "NVDA"], START, END)
    assert calls == ["AAPL", "NVDA"]
    assert len(_files(tmp_path / "prices")) == 2
    second = src.closes("us", ["AAPL", "NVDA"], START, END)
    assert calls == ["AAPL", "NVDA"]  # 두 번째는 fetch 0
    assert first == second == {"AAPL": BARS, "NVDA": BARS}


def test_one_failure_writes_nothing(tmp_path):
    def fetch(code, start, end):
        if code == "NVDA":
            raise ConnectionError("offline")
        return BARS

    src = FdrPrices(tmp_path / "prices", fetch=fetch)
    with pytest.raises(PriceError):
        src.closes("us", ["AAPL", "NVDA", "MSFT"], START, END)
    assert _files(tmp_path / "prices") == []


def test_cache_is_write_once(tmp_path):
    src = FdrPrices(tmp_path / "prices", fetch=lambda c, s, e: BARS)
    src.closes("us", ["AAPL"], START, END)
    other = FdrPrices(tmp_path / "prices", fetch=lambda c, s, e: [("2025-01-02", 1.0), ("2025-12-30", 2.0)])
    assert other.closes("us", ["AAPL"], START, END) == {"AAPL": BARS}  # 캐시가 이긴다


class _FakeFrame:
    """pandas 없이 DataFrame의 df["Close"].items()만 흉내낸다."""

    def __init__(self, rows):
        self.columns = ["Close"] if rows is not None else []
        self._rows = rows or []

    def __getitem__(self, key):
        rows = self._rows
        return types.SimpleNamespace(items=lambda: iter(rows))


class _Day:
    def __init__(self, iso):
        self.iso = iso

    def strftime(self, _fmt):
        return self.iso


def _install_fdr(monkeypatch, frame):
    calls = []

    def data_reader(code, start, end):
        calls.append((code, start, end))
        return frame

    monkeypatch.setitem(sys.modules, "FinanceDataReader", types.SimpleNamespace(DataReader=data_reader))
    return calls


def test_fdr_fetch_converts_and_clips(monkeypatch):
    nan = float("nan")
    rows = [(_Day("2025-01-02"), 100), (_Day("2025-06-02"), nan), (_Day("2025-12-31"), 110.5),
            (_Day("2026-01-01"), 999)]
    calls = _install_fdr(monkeypatch, _FakeFrame(rows))
    assert prices._fdr_fetch("AAPL", START, END) == [("2025-01-02", 100.0), ("2025-12-31", 110.5)]
    assert calls == [("AAPL", START, "2026-01-01")]  # 미국 소스는 end가 그날을 빼서 하루 뒤까지 요청


def test_fdr_fetch_empty_is_price_error(monkeypatch):
    _install_fdr(monkeypatch, _FakeFrame([]))
    with pytest.raises(PriceError):
        prices._fdr_fetch("AAPL", START, END)


def test_fdr_fetch_partial_range_is_price_error(monkeypatch):
    _install_fdr(monkeypatch, _FakeFrame([(_Day("2025-01-02"), 100), (_Day("2025-06-30"), 101)]))
    with pytest.raises(PriceError):
        prices._fdr_fetch("AAPL", START, END)


def test_fdr_fetch_wraps_exceptions(monkeypatch):
    def boom(code, start, end):
        raise OSError("network down")

    monkeypatch.setitem(sys.modules, "FinanceDataReader", types.SimpleNamespace(DataReader=boom))
    with pytest.raises(PriceError):
        prices._fdr_fetch("AAPL", START, END)


# ---- L2a daily(): 시가·종가·거래량 + 준비 기간 (D157·D158) ------------------------------

LEAD = "2023-11-29"  # START − 400일
DAILY = [("2023-11-29", 90.0, 91.0, 500), ("2025-01-02", 100.0, 101.0, 1200),
         ("2025-04-12", None, 101.0, 0), ("2025-12-30", 108.0, 110.0, None)]


def _daily_src(tmp_path, rows=None, calls=None):
    calls = [] if calls is None else calls

    def fetch_daily(code, lead_from, start, end):
        calls.append((code, lead_from, start, end))
        return list(rows or DAILY)

    return FdrPrices(tmp_path / "prices", fetch_daily=fetch_daily), calls


def _daily_path(tmp_path, code="005930", market="kr", lead=LEAD):
    return tmp_path / "prices" / "fdr" / "daily" / market / f"{code}_{lead}_{START}_{END}.json"


def test_daily_cache_key_and_reuse(tmp_path):
    src, calls = _daily_src(tmp_path)
    first = src.daily("kr", ["005930", "000660"], LEAD, START, END)
    assert first == {"005930": DAILY, "000660": DAILY}
    assert calls == [("005930", LEAD, START, END), ("000660", LEAD, START, END)]
    data = json.loads(_daily_path(tmp_path).read_text(encoding="utf-8"))
    assert data["format"] == 2
    assert {k: data[k] for k in ("source", "kind", "fields", "market", "code", "lead_from", "start", "end")} == {
        "source": "fdr", "kind": "daily", "fields": ["open", "close", "volume"], "market": "kr",
        "code": "005930", "lead_from": LEAD, "start": START, "end": END}
    assert data["bars"] == [list(r) for r in DAILY] and data["hash"] == fingerprint(DAILY)
    assert src.daily("kr", ["005930", "000660"], LEAD, START, END) == first  # 캐시: 받기 0, None·0 그대로
    assert len(calls) == 2
    assert all(isinstance(r[3], int) for r in first["005930"] if r[3] is not None)


def test_daily_other_lead_is_other_file(tmp_path):
    src, calls = _daily_src(tmp_path)
    src.daily("kr", ["005930"], LEAD, START, END)
    src.daily("kr", ["005930"], START, START, END)  # A: lead_from = start → 다른 파일
    assert sorted(_files(tmp_path / "prices")) == sorted([_daily_path(tmp_path), _daily_path(tmp_path, lead=START)])
    assert len(calls) == 2


@pytest.mark.parametrize("change", [
    lambda d: d["bars"][1].__setitem__(3, 9999),           # 거래량만 바뀜
    lambda d: d.__setitem__("hash", "sha256:" + "0" * 64),
    lambda d: d.__setitem__("kind", "bars"),
    lambda d: d.__setitem__("fields", ["open", "close"]),
    lambda d: d.__setitem__("lead_from", START),
    lambda d: d.__setitem__("format", 1),
])
def test_daily_key_or_fingerprint_mismatch_is_refused(tmp_path, change):
    src, calls = _daily_src(tmp_path)
    src.daily("kr", ["005930"], LEAD, START, END)
    path = _daily_path(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    tampered = path.read_bytes()
    with pytest.raises(CacheMismatch):
        src.daily("kr", ["005930"], LEAD, START, END)
    assert path.read_bytes() == tampered and len(calls) == 1  # 다시 받아 덮어쓰지 않는다


def test_daily_one_failure_writes_nothing(tmp_path):
    def fetch_daily(code, lead_from, start, end):
        if code == "000660":
            raise ConnectionError("offline")
        return DAILY

    with pytest.raises(PriceError):
        FdrPrices(tmp_path / "prices", fetch_daily=fetch_daily).daily("kr", ["005930", "000660"], LEAD, START, END)
    assert _files(tmp_path / "prices") == []


def test_daily_lead_after_start_is_refused(tmp_path):
    src, calls = _daily_src(tmp_path)
    with pytest.raises(PriceError):
        src.daily("kr", ["005930"], "2025-02-01", START, END)
    assert calls == []


class _Frame:
    """pandas 없이 df[열].items()만 흉내낸다 (열 여러 개)."""

    def __init__(self, columns):
        self.columns = list(columns)
        self._cols = columns

    def __getitem__(self, key):
        rows = self._cols[key]
        return types.SimpleNamespace(items=lambda: iter(rows))


class _Key(_Day):
    def __hash__(self):
        return hash(self.iso)

    def __eq__(self, other):
        return isinstance(other, _Day) and other.iso == self.iso


def _frame(rows):
    """rows = [(날짜, 시가, 종가, 거래량)]"""
    days = [_Key(r[0]) for r in rows]
    return _Frame({name: list(zip(days, [r[i] for r in rows])) for i, name in ((1, "Open"), (2, "Close"), (3, "Volume"))})


def test_fdr_daily_volume_nan_zero_and_clip(monkeypatch):
    nan = float("nan")
    calls = _install_fdr(monkeypatch, _frame([
        ("2023-11-28", 1, 1, 1),            # lead_from 전 → 뺌
        ("2023-11-29", 90, 91, 500.0),      # 준비 기간
        ("2025-01-02", 100, 101, 1200.0),
        ("2025-04-12", 0, 101, 0.0),        # 거래정지: 시가 0 → None, 거래량 0 → 0
        ("2025-06-02", 101, nan, 7.0),      # 종가 NaN → 뺌
        ("2025-12-30", 108, 110, nan),      # 거래량 NaN → None
        ("2026-01-01", 1, 2, 3),            # end 뒤 → 뺌
    ]))
    got = prices._fdr_daily("005930", LEAD, START, END)
    assert got == DAILY
    assert [type(r[3]) for r in got] == [int, int, int, type(None)]
    assert calls == [("005930", LEAD, "2026-01-01")]  # lead_from부터, end + 1일까지 요청


def test_fdr_daily_new_listing_short_lead_is_ok(monkeypatch):
    """신규 상장: lead_from 쪽 봉이 거의 없어도 [start, end]를 덮으면 통과 (D158)."""
    _install_fdr(monkeypatch, _frame([("2025-01-03", 50, 51, 10), ("2025-12-31", 60, 61, 20)]))
    assert prices._fdr_daily("373220", LEAD, START, END) == [
        ("2025-01-03", 50.0, 51.0, 10), ("2025-12-31", 60.0, 61.0, 20)]


def test_fdr_daily_start_side_range_check_fails(monkeypatch):
    """구간 중간 상장(첫 봉이 start + 7일보다 늦음)은 PriceError. end 쪽 검사도 그대로."""
    _install_fdr(monkeypatch, _frame([("2025-03-02", 50, 51, 10), ("2025-12-31", 60, 61, 20)]))
    with pytest.raises(PriceError):
        prices._fdr_daily("X", LEAD, START, END)
    _install_fdr(monkeypatch, _frame([("2025-01-02", 50, 51, 10), ("2025-06-30", 60, 61, 20)]))
    with pytest.raises(PriceError):  # end 쪽도 그대로
        prices._fdr_daily("X", LEAD, START, END)


def test_fdr_daily_needs_volume_column(monkeypatch):
    rows = [(_Key(START), 1.0), (_Key(END), 2.0)]
    _install_fdr(monkeypatch, _Frame({"Open": rows, "Close": rows}))
    with pytest.raises(PriceError):
        prices._fdr_daily("005930", LEAD, START, END)


def test_fake_daily_fixed_volume_no_lead():
    fake = FakePrices()
    got = fake.daily("kr", ["005930", "000660"], "2024-01-01", "2025-01-02", "2025-01-08")
    bars = fake.bars("kr", ["005930", "000660"], "2025-01-02", "2025-01-08")
    assert got == {c: [(d, o, cl, prices.FAKE_VOLUME) for d, o, cl in b] for c, b in bars.items()}
    assert got["005930"][0][0] == "2025-01-02"  # 준비 기간 봉 없음
    with pytest.raises(PriceError):
        fake.daily("kr", ["999999"], START, START, END)
    with pytest.raises(PriceError):
        fake.daily("kr", ["005930"], "2025-02-01", START, END)
