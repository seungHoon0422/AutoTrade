"""L1c 백테스트 시세: 시가 포함 bars(), 일별 환율 fx(), 캐시 지문 대조, 가짜 환율. 네트워크 없음."""
import json
import sys
import types

import pytest

from app import prices
from app.prices import CacheMismatch, FakePrices, FdrPrices, PriceError, fingerprint

START, END = "2025-01-02", "2025-12-31"
DAY_BARS = [("2025-01-02", 100.0, 101.0), ("2025-04-12", None, 101.0), ("2025-12-30", 108.0, 110.0)]
FX = [("2025-01-02", 1473.38), ("2025-12-31", 1439.55)]


def _files(root):
    return sorted(p for p in root.rglob("*") if p.is_file()) if root.exists() else []


def _src(tmp_path, bars=None, fx=None, calls=None):
    calls = [] if calls is None else calls

    def fetch_bars(code, start, end):
        calls.append(("bars", code))
        return list(bars or DAY_BARS)

    def fetch_fx(pair, start, end):
        calls.append(("fx", pair))
        return list(fx or FX)

    def fetch_closes(code, start, end):
        calls.append(("closes", code))
        return [(d, c) for d, _, c in (bars or DAY_BARS)]

    return FdrPrices(tmp_path / "prices", fetch=fetch_closes, fetch_bars=fetch_bars, fetch_fx=fetch_fx), calls


# ---- 시가 포함 bars() ---------------------------------------------------------

def test_bars_carry_open_and_cache_once(tmp_path):
    src, calls = _src(tmp_path)
    first = src.bars("kr", ["005930", "000660"], START, END)
    assert first == {"005930": DAY_BARS, "000660": DAY_BARS}
    assert calls == [("bars", "005930"), ("bars", "000660")]
    second = src.bars("kr", ["005930", "000660"], START, END)
    assert calls == [("bars", "005930"), ("bars", "000660")]  # 두 번째는 받기 0
    assert second == first  # 시가 None(거래정지)도 그대로 돌아옴


def test_bars_cache_file_format(tmp_path):
    src, _ = _src(tmp_path)
    src.bars("kr", ["005930"], START, END)
    path = tmp_path / "prices" / "fdr" / "bars" / "kr" / f"005930_{START}_{END}.json"
    assert _files(tmp_path / "prices") == [path]
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["format"] == 2
    assert (data["source"], data["kind"], data["market"], data["code"]) == ("fdr", "bars", "kr", "005930")
    assert (data["start"], data["end"]) == (START, END)
    assert data["bars"] == [list(b) for b in DAY_BARS]
    assert data["hash"] == fingerprint(DAY_BARS) and data["hash"].startswith("sha256:")


def test_bars_one_failure_writes_nothing(tmp_path):
    def fetch_bars(code, start, end):
        if code == "000660":
            raise ConnectionError("offline")
        return DAY_BARS

    src = FdrPrices(tmp_path / "prices", fetch_bars=fetch_bars)
    with pytest.raises(PriceError):
        src.bars("kr", ["005930", "000660"], START, END)
    assert _files(tmp_path / "prices") == []


def test_bars_do_not_touch_v1_closes_cache(tmp_path):
    """엔진 v1의 closes()·옛 캐시 경로는 그대로 — bars()는 다른 폴더만 쓴다."""
    src, calls = _src(tmp_path)
    src.closes("kr", ["005930"], START, END)
    v1 = tmp_path / "prices" / "fdr" / "kr" / f"005930_{START}_{END}.json"
    before = v1.read_bytes()
    assert "format" not in json.loads(before)  # 옛 형식 그대로 씀
    src.bars("kr", ["005930"], START, END)
    assert v1.read_bytes() == before
    assert src.closes("kr", ["005930"], START, END) == {"005930": [(d, c) for d, _, c in DAY_BARS]}
    assert calls == [("closes", "005930"), ("bars", "005930")]


# ---- 환율 fx() ----------------------------------------------------------------

def test_fx_cache_write_then_read(tmp_path):
    src, calls = _src(tmp_path)
    assert src.fx("fdr", START, END) == FX
    path = tmp_path / "prices" / "fdr" / "fx" / f"USD-KRW_{START}_{END}.json"
    assert _files(tmp_path / "prices") == [path]
    data = json.loads(path.read_text(encoding="utf-8"))
    assert (data["format"], data["kind"], data["series"], data["pair"]) == (2, "fx", "fdr", "USD/KRW")
    assert data["bars"] == [list(r) for r in FX] and data["hash"] == fingerprint(FX)

    again, calls2 = _src(tmp_path, fx=[("2025-01-02", 1.0), ("2025-12-31", 2.0)])
    assert again.fx("fdr", START, END) == FX  # 캐시가 이긴다 (D27)
    assert calls == [("fx", "USD/KRW")] and calls2 == []


def test_fx_unknown_series_is_refused_without_call(tmp_path):
    src, calls = _src(tmp_path)
    with pytest.raises(PriceError):
        src.fx("EUR/KRW", START, END)
    assert calls == [] and _files(tmp_path / "prices") == []


def test_fx_failure_writes_nothing(tmp_path):
    def boom(pair, start, end):
        raise OSError("network down")

    src = FdrPrices(tmp_path / "prices", fetch_fx=boom)
    with pytest.raises(PriceError):
        src.fx("fdr", START, END)
    assert _files(tmp_path / "prices") == []


# ---- 지문 대조 -----------------------------------------------------------------

def _tamper(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path.read_bytes()


@pytest.mark.parametrize("change", [
    lambda d: d["bars"][0].__setitem__(2, 999.0),          # 내용만 바뀜
    lambda d: d.__setitem__("hash", "sha256:" + "0" * 64),  # 지문만 바뀜
    lambda d: d.pop("hash"),
    lambda d: d.__setitem__("format", 1),
    lambda d: d.__setitem__("code", "000660"),             # 다른 키의 파일
])
def test_bars_fingerprint_mismatch_is_refused(tmp_path, change):
    src, calls = _src(tmp_path)
    src.bars("kr", ["005930"], START, END)
    path = tmp_path / "prices" / "fdr" / "bars" / "kr" / f"005930_{START}_{END}.json"
    tampered = _tamper(path, change)
    with pytest.raises(CacheMismatch):
        src.bars("kr", ["005930"], START, END)
    assert path.read_bytes() == tampered  # 조용히 다시 받아 덮어쓰지 않는다
    assert calls == [("bars", "005930")]


def test_fx_fingerprint_mismatch_is_refused(tmp_path):
    src, calls = _src(tmp_path)
    src.fx("fdr", START, END)
    path = tmp_path / "prices" / "fdr" / "fx" / f"USD-KRW_{START}_{END}.json"
    tampered = _tamper(path, lambda d: d["bars"][1].__setitem__(1, 1500.0))
    with pytest.raises(CacheMismatch):
        src.fx("fdr", START, END)
    assert path.read_bytes() == tampered and calls == [("fx", "USD/KRW")]


def test_cache_mismatch_is_price_error():
    """실행·검증 쪽은 PriceError 하나로 받는다 (기존 시세 실패 경로)."""
    assert issubclass(CacheMismatch, PriceError)


def test_concurrent_write_with_other_values_is_refused(tmp_path):
    """받는 사이 다른 실행이 같은 키를 먼저 썼고 값이 다르면 거부, 같으면 통과."""
    path = tmp_path / "prices" / "fdr" / "fx" / f"USD-KRW_{START}_{END}.json"
    first, _ = _src(tmp_path)

    def racing(value):
        def fetch_fx(symbol, start, end):
            first.fx("fdr", start, end)  # 먼저 FX 값으로 캐시를 씀
            return value
        return FdrPrices(tmp_path / "prices", fetch_fx=fetch_fx)

    with pytest.raises(CacheMismatch):
        racing([("2025-01-02", 1.0), ("2025-12-31", 2.0)]).fx("fdr", START, END)
    written = path.read_bytes()
    assert json.loads(written)["bars"] == [list(r) for r in FX]

    path.unlink()
    assert racing(list(FX)).fx("fdr", START, END) == FX
    assert _files(tmp_path / "prices") == [path]  # tmp 파일 안 남음


# ---- FDR 받기 (가짜 모듈) --------------------------------------------------------

class _Day:
    def __init__(self, iso):
        self.iso = iso

    def strftime(self, _fmt):
        return self.iso

    def __hash__(self):
        return hash(self.iso)

    def __eq__(self, other):
        return isinstance(other, _Day) and other.iso == self.iso


class _Frame:
    """pandas 없이 df[열].items()만 흉내낸다."""

    def __init__(self, columns):
        self.columns = list(columns)
        self._cols = columns

    def __getitem__(self, key):
        rows = self._cols[key]
        return types.SimpleNamespace(items=lambda: iter(rows))


def _install_fdr(monkeypatch, frame):
    calls = []

    def data_reader(code, start, end):
        calls.append((code, start, end))
        return frame

    monkeypatch.setitem(sys.modules, "FinanceDataReader", types.SimpleNamespace(DataReader=data_reader))
    return calls


def test_fdr_day_bars_open_zero_is_none_and_clips(monkeypatch):
    nan = float("nan")
    days = [_Day(d) for d in ("2025-01-02", "2025-04-12", "2025-06-02", "2025-07-01", "2025-12-31", "2026-01-01")]
    opens = [100, 0, 101, nan, 109.5, 1]   # 0 = 거래정지(국내 FDR), NaN = 시가 없음
    closes = [101, 101, nan, 102, 110.5, 2]  # 종가 NaN인 날은 뺀다
    calls = _install_fdr(monkeypatch, _Frame({"Open": list(zip(days, opens)), "Close": list(zip(days, closes))}))
    assert prices._fdr_day_bars("005930", START, END) == [
        ("2025-01-02", 100.0, 101.0), ("2025-04-12", None, 101.0), ("2025-07-01", None, 102.0),
        ("2025-12-31", 109.5, 110.5),
    ]
    assert calls == [("005930", START, "2026-01-01")]


def test_fdr_day_bars_needs_open_column(monkeypatch):
    _install_fdr(monkeypatch, _Frame({"Close": [(_Day(START), 1.0), (_Day(END), 2.0)]}))
    with pytest.raises(PriceError):
        prices._fdr_day_bars("005930", START, END)


def test_fdr_day_bars_partial_range_is_price_error(monkeypatch):
    rows = [(_Day("2025-01-02"), 100), (_Day("2025-06-30"), 101)]
    _install_fdr(monkeypatch, _Frame({"Open": rows, "Close": rows}))
    with pytest.raises(PriceError):
        prices._fdr_day_bars("005930", START, END)


def test_default_fx_fetch_reads_close(monkeypatch, tmp_path):
    rows = [(_Day("2025-01-02"), 1473.38), (_Day("2025-12-31"), 1439.55), (_Day("2026-01-01"), 1.0)]
    calls = _install_fdr(monkeypatch, _Frame({"Open": rows, "Close": rows}))
    assert FdrPrices(tmp_path / "prices").fx("fdr", START, END) == FX
    assert calls == [("USD/KRW", START, "2026-01-01")]


def test_fred_series_reads_its_column_and_own_cache(monkeypatch, tmp_path):
    """FX_SERIES 두 행 (D140): fred_dexkous = FDR "FRED:DEXKOUS"의 DEXKOUS 열, NaN(미국 공휴일) 뺌, 경로가 야후와 다름."""
    nan = float("nan")
    rows = [(_Day("2025-01-02"), 1472.52), (_Day("2025-01-20"), nan), (_Day("2025-12-31"), 1444.55)]
    calls = _install_fdr(monkeypatch, _Frame({"DEXKOUS": rows}))
    src = FdrPrices(tmp_path / "prices")
    assert src.fx("fred_dexkous", START, END) == [("2025-01-02", 1472.52), ("2025-12-31", 1444.55)]
    assert calls == [("FRED:DEXKOUS", START, "2026-01-01")]
    fred = tmp_path / "prices" / "fdr" / "fx" / f"FRED-DEXKOUS_{START}_{END}.json"
    assert _files(tmp_path / "prices") == [fred]
    assert json.loads(fred.read_text(encoding="utf-8"))["series"] == "fred_dexkous"

    yahoo = [(_Day("2025-01-02"), 1473.38), (_Day("2025-12-31"), 1439.55)]
    _install_fdr(monkeypatch, _Frame({"Open": yahoo, "Close": yahoo}))
    assert src.fx("fdr", START, END) == FX  # 다른 시리즈 = 다른 파일, 안 섞임
    assert len(_files(tmp_path / "prices")) == 2


def test_fx_series_table_has_both_rows():
    assert set(prices.FX_SERIES) == {"fdr", "fred_dexkous"}
    assert prices.FX_SERIES["fdr"]["symbol"] == "USD/KRW" and prices.FX_SERIES["fred_dexkous"]["symbol"] == "FRED:DEXKOUS"


# ---- 가짜 모드 -----------------------------------------------------------------

def test_fake_bars_open_is_previous_close():
    fake = FakePrices()
    bars = fake.bars("kr", ["005930", "000660"], "2025-01-02", "2025-01-08")
    assert bars["005930"] == [
        ("2025-01-02", 100.0, 100.0), ("2025-01-03", 100.0, 95.0), ("2025-01-06", 95.0, 91.0),
        ("2025-01-07", 91.0, 110.0), ("2025-01-08", 110.0, 120.0),
    ]
    closes = fake.closes("kr", ["005930", "000660"], "2025-01-02", "2025-01-08")
    assert {c: [(d, p) for d, _, p in b] for c, b in bars.items()} == closes  # 종가는 v1과 같음
    assert fake.bars("kr", ["005930"], "2025-01-06", "2025-01-07")["005930"] == [
        ("2025-01-06", 95.0, 91.0), ("2025-01-07", 91.0, 110.0)]  # 잘라도 시가는 전날 종가


def test_fake_bars_unknown_code():
    with pytest.raises(PriceError):
        FakePrices().bars("kr", ["999999"], "2025-01-02", "2025-01-08")


def test_fake_fx():
    fake = FakePrices()
    assert fake.fx("fdr", "2025-01-02", "2025-01-08") == [
        ("2025-01-02", 1400.0), ("2025-01-03", 1410.0), ("2025-01-06", 1390.0),
        ("2025-01-07", 1420.0), ("2025-01-08", 1430.0),
    ]
    assert fake.fx("fdr", "2025-01-03", "2025-01-06") == [("2025-01-03", 1410.0), ("2025-01-06", 1390.0)]
    assert fake.fx("fred_dexkous", "2025-01-02", "2025-01-08") == fake.fx("fdr", "2025-01-02", "2025-01-08")
    with pytest.raises(PriceError):
        fake.fx("EUR/KRW", "2025-01-02", "2025-01-08")


def test_fake_dates_match_price_fixture():
    fx = json.loads(prices.FAKE_FX_PATH.read_text(encoding="utf-8"))
    px = json.loads(prices.FIXTURE_PATH.read_text(encoding="utf-8"))
    assert fx["dates"] == px["dates"]
    assert all(len(v) == len(fx["dates"]) for v in fx["rates"].values())


def test_fake_mode_picks_fake_source(monkeypatch):
    monkeypatch.setenv("AUTOTRADE_PRICES", "fake")
    src = prices.price_source()
    assert isinstance(src, FakePrices) and src.fx("fdr", "2025-01-02", "2025-01-02") == [("2025-01-02", 1400.0)]


def test_fingerprint_is_stable_across_json_roundtrip():
    assert fingerprint(DAY_BARS) == fingerprint(json.loads(json.dumps([list(b) for b in DAY_BARS])))
    assert fingerprint(FX) != fingerprint([("2025-01-02", 1473.38), ("2025-12-31", 1439.56)])
