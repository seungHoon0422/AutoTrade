"""L1b 가드레일 로더·검사. 실제 guardrails/는 읽기만 — 잘못된 파일은 tmp 사본을 고쳐 경로만 바꿔 본다."""
import shutil

import pytest
import yaml
from fastapi.testclient import TestClient

from app import guardrails
from app.guardrails import GuardrailsError
from app.main import app

NAMES = {"DEFAULTS_PATH": "defaults.yaml", "BACKTEST_PATH": "backtest.yaml",
         "UNIVERSE_PATH": "universe.yaml", "COSTS_PATH": "costs.yaml"}


@pytest.fixture
def files(tmp_path, monkeypatch):
    """실제 파일 사본으로 경로를 돌린다. edit(name, fn) = yaml을 읽어 fn으로 고쳐 다시 씀."""
    for attr, name in NAMES.items():
        shutil.copy(getattr(guardrails, attr), tmp_path / name)
        monkeypatch.setattr(guardrails, attr, tmp_path / name)

    def edit(name, fn):
        path = tmp_path / name
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        fn(data)
        path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

    def write(name, text):
        (tmp_path / name).write_text(text, encoding="utf-8")

    edit.write = write
    return edit


def cond(**over):
    base = guardrails.conditions("us", "2025", engine_version=1, price_source="fdr")
    base.update(over)
    return base


# ── 정상 읽기 ────────────────────────────────────────────────────

def test_real_files_pass_check():
    guardrails.check()


def test_current_engine_conditions_unchanged():
    assert guardrails.backtest() == {"period": {"start": "2025-01-02", "end": "2025-12-31"}, "capital_krw": 10_000_000}
    assert guardrails.universe("kr")["as_of"] == "2025-01-02"
    assert guardrails.universe("kr")["symbols"][0] == {"code": "005930", "name": "삼성전자"}


def test_conditions_bundle_for_window():
    kr = guardrails.conditions("kr", "2023", engine_version=2, price_source="fdr")
    us = guardrails.conditions("us", "2023", engine_version=2, price_source="fdr")
    assert kr["window"] == {"id": "2023", "start": "2023-01-02", "end": "2023-12-31"}
    assert (kr["universe_as_of"], us["universe_as_of"]) == ("2023-01-02", "2023-01-03")
    assert (kr["fx_source"], us["fx_source"]) == (None, "fred_dexkous")
    assert (kr["fill"], kr["quantity"], kr["capital_krw"]) == ("next_open", "whole_shares", 10_000_000)
    assert set(kr["costs_table"]) == {"commission_bps", "sell_tax_bps"}
    assert set(us["costs_table"]) == {"commission_bps", "sec_fee_per_million_usd", "taf_per_share_usd", "fx_spread_bps"}
    assert kr["conditions_key"].startswith("sha256:") and kr["conditions_key"] != us["conditions_key"]


def test_cost_table_keeps_rows_in_window_without_src():
    t = guardrails.cost_table("us", "2022-01-03", "2022-12-31")
    assert [r["rate"] for r in t["sec_fee_per_million_usd"]] == [5.10, 22.90]  # 2021-02-25 행 + 2022-05-14 행
    assert t["taf_per_share_usd"] == [{"from": "2022-01-01", "rate": 0.000130, "cap": 6.49}]
    assert all("src" not in r for rows in t.values() for r in rows)


# ── as_of 검사 ───────────────────────────────────────────────────

@pytest.mark.parametrize("as_of", ["2024-12-31", "2025-01-10"])  # start 전(미래 정보), start+8일
def test_as_of_outside_window_start_is_rejected(files, as_of):
    files("universe.yaml", lambda d: d["snapshots"]["2025"]["kr"].update(as_of=as_of))
    with pytest.raises(GuardrailsError, match="as_of"):
        guardrails.universe("kr", "2025")
    with pytest.raises(GuardrailsError):
        guardrails.check()


def test_as_of_up_to_seven_days_after_start_is_ok(files):
    files("universe.yaml", lambda d: d["snapshots"]["2025"]["us"].update(as_of="2025-01-09"))
    assert guardrails.universe("us", "2025")["as_of"] == "2025-01-09"


# ── 비용 행 고르기 경계 ──────────────────────────────────────────

@pytest.mark.parametrize("day, rate", [
    ("2021-01-01", 22.10),  # 첫 행 시작일
    ("2021-02-24", 22.10),  # 다음 행 전날
    ("2021-02-25", 5.10),   # 다음 행 시작일 당일부터
    ("2025-05-13", 27.80),
    ("2025-05-14", 0.00),
    ("2030-01-01", 20.60),  # 마지막 행은 끝없이
])
def test_cost_row_starts_on_its_from_date(day, rate):
    assert guardrails.cost_rows("us", day)["sec_fee_per_million_usd"]["rate"] == rate


def test_cost_rows_by_market():
    kr = guardrails.cost_rows("kr", "2024-12-31")
    assert kr == {"commission_bps": {"from": "2021-01-01", "buy": 1.5, "sell": 1.5},
                  "sell_tax_bps": {"from": "2024-01-01", "KOSPI": 18, "KOSDAQ": 18}}
    assert guardrails.cost_rows("kr", "2025-01-01")["sell_tax_bps"]["KOSPI"] == 15
    us = guardrails.cost_rows("us", "2025-06-30")
    assert us["fx_spread_bps"]["value"] == 5 and us["taf_per_share_usd"]["cap"] == 8.30


def test_cost_row_before_first_row_is_rejected():
    with pytest.raises(GuardrailsError, match="적용할 행"):
        guardrails.cost_rows("kr", "2020-12-31")


# ── conditions_key 결정성 ────────────────────────────────────────

def test_key_is_deterministic():
    a = guardrails.conditions("kr", "2025", engine_version=1, price_source="fdr")
    b = guardrails.conditions("kr", "2025", engine_version=1, price_source="fdr")
    assert a["conditions_key"] == b["conditions_key"] == guardrails.conditions_key(a)
    shuffled = {k: a[k] for k in reversed(list(a))}
    assert guardrails.conditions_key(shuffled) == a["conditions_key"]


def test_key_ignores_extra_fields():
    assert guardrails.conditions_key(cond(costs_table={}, note="x")) == guardrails.conditions_key(cond())


@pytest.mark.parametrize("field, value", [
    ("engine_version", 2),
    ("market", "kr"),
    ("window", {"id": "2024", "start": "2024-01-02", "end": "2024-12-31"}),
    ("capital_krw", 10_000_001),
    ("universe_as_of", "2025-01-03"),
    ("price_source", "toss"),
    ("fx_source", None),
    ("fill", "close"),
    ("quantity", "fractional"),
    ("costs_hash", "sha256:" + "0" * 64),
])
def test_one_field_changes_key(field, value):
    assert guardrails.conditions_key(cond(**{field: value})) != cond()["conditions_key"]


def test_key_needs_every_field():
    c = cond()
    del c["fill"]
    with pytest.raises(ValueError, match="fill"):
        guardrails.conditions_key(c)


def test_cost_value_change_changes_key_but_src_memo_does_not(files):
    before = cond()["conditions_key"]
    files("costs.yaml", lambda d: d["us"]["sec_fee_per_million_usd"][4].update(src="메모만 바꿈"))
    assert cond()["conditions_key"] == before
    files("costs.yaml", lambda d: d["us"]["commission_bps"][0].update(buy=9))
    assert cond()["conditions_key"] != before


def test_excluded_is_recorded_but_not_in_key(files):
    """L1e1: excluded는 기록·표시용. 목록이 바뀌어도 conditions_key는 그대로 (KEY_FIELDS 밖)."""
    c = cond()
    assert c["costs_excluded"] == ["slippage", "capital_gains_tax", "dividends"]
    files("costs.yaml", lambda d: d["excluded"].pop())
    after = cond()
    assert after["costs_excluded"] == ["slippage", "capital_gains_tax"]
    assert after["conditions_key"] == c["conditions_key"]


def test_cost_row_outside_window_does_not_change_key(files):
    before = cond()["conditions_key"]  # us 2025
    files("costs.yaml", lambda d: d["us"]["taf_per_share_usd"][-1].update(rate=0.0002))  # 2027 행
    assert cond()["conditions_key"] == before


# ── 잘못된 파일 → 시작 막힘 ──────────────────────────────────────

BAD = [
    ("backtest.yaml", lambda d: d.pop("windows"), "windows"),
    ("backtest.yaml", lambda d: d["windows"].reverse(), "순"),
    ("backtest.yaml", lambda d: d["windows"][0].update(start="2021-13-01"), "날짜"),
    ("backtest.yaml", lambda d: d["windows"][1].update(end="2021-12-01"), "start"),
    ("backtest.yaml", lambda d: d["windows"][1].update(id=2022), "id"),
    ("backtest.yaml", lambda d: d.update(capital_krw="1000만"), "capital_krw"),
    ("backtest.yaml", lambda d: d.pop("fill"), "fill"),
    ("universe.yaml", lambda d: d["snapshots"].pop("2022"), "2022"),
    ("universe.yaml", lambda d: d["snapshots"]["2021"]["us"].pop("as_of"), "as_of"),
    ("universe.yaml", lambda d: d["snapshots"]["2021"]["kr"]["symbols"][0].update(code=5930), "code"),
    ("universe.yaml", lambda d: d["snapshots"]["2021"]["kr"]["symbols"].append({"code": "005930", "name": "x"}), "중복"),
    ("costs.yaml", lambda d: d["kr"].pop("sell_tax_bps"), "sell_tax_bps"),
    ("costs.yaml", lambda d: d["kr"]["sell_tax_bps"][1].update({"from": "2020-06-01"}), "순"),
    ("costs.yaml", lambda d: d["us"]["taf_per_share_usd"][0].pop("cap"), "cap"),
    ("costs.yaml", lambda d: d["us"]["commission_bps"][0].update(sell=-1), "숫자"),
    ("costs.yaml", lambda d: d["fx"]["spread_bps"][0].update(value="5bp"), "숫자"),
    ("costs.yaml", lambda d: d["kr"]["commission_bps"][0].pop("src"), "src"),
    ("costs.yaml", lambda d: d["kr"]["commission_bps"][0].update({"from": "2021-02-01"}), "적용할 행"),  # 2021 구간 시작 못 덮음
    ("costs.yaml", lambda d: d["fx"].pop("source"), "source"),
    ("costs.yaml", lambda d: d.pop("excluded"), "excluded"),  # L1e1: 화면 "넣지 않은 것" 기록
    ("costs.yaml", lambda d: d.update(excluded="slippage"), "excluded"),
    ("costs.yaml", lambda d: d["excluded"].append("slippage"), "excluded"),
]


@pytest.mark.parametrize("name, fn, msg", BAD)
def test_bad_file_fails_check(files, name, fn, msg):
    files(name, fn)
    with pytest.raises(GuardrailsError, match=msg):
        guardrails.check()


@pytest.mark.parametrize("name, text", [("costs.yaml", "kr: [unclosed"), ("backtest.yaml", "- just\n- a list\n")])
def test_unreadable_file_fails_check(files, name, text):
    files.write(name, text)
    with pytest.raises(GuardrailsError, match=name):
        guardrails.check()


def test_missing_file_fails_check(files):
    guardrails.UNIVERSE_PATH.unlink()
    with pytest.raises(GuardrailsError, match="universe.yaml"):
        guardrails.check()


def test_bad_file_blocks_app_start(files, tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("AUTOTRADE_PRICES", "fake")
    files("costs.yaml", lambda d: d["us"].pop("commission_bps"))
    with pytest.raises(GuardrailsError):
        with TestClient(app):
            pass
