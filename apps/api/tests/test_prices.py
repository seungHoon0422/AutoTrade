"""시세 공급자 검증 — docs/steps/S3a.arch.md 10절 케이스 8~10. 네트워크 없음."""
import sys
import types

import pytest

from app import prices
from app.prices import FdrPrices, PriceError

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
