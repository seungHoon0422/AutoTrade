"""guardrails/ 파일 모양 검사 (D135). 값이 아니라 구조·순서·미래 정보만 본다."""
import yaml

from app import guardrails


def test_windows_are_five_years_in_order():
    ws = guardrails.windows()
    assert [w["id"] for w in ws] == ["2021", "2022", "2023", "2024", "2025"]
    assert all(w["start"][:4] == w["end"][:4] == w["id"] for w in ws)


def test_current_engine_uses_last_window():
    assert guardrails.backtest()["period"] == {"start": "2025-01-02", "end": "2025-12-31"}


def test_every_snapshot_loads_ten_symbols():
    for w in guardrails.windows():
        for market in ("kr", "us"):
            uni = guardrails.universe(market, w["id"])
            assert len(uni["symbols"]) == 10
            assert w["start"] <= uni["as_of"]


def test_2023_markets_start_on_different_days():
    assert guardrails.universe("kr", "2023")["as_of"] == "2023-01-02"
    assert guardrails.universe("us", "2023")["as_of"] == "2023-01-03"


def test_costs_rows_sorted_and_slippage_excluded():
    data = yaml.safe_load(guardrails.COSTS_PATH.read_text(encoding="utf-8"))
    tables = [data["kr"]["commission_bps"], data["kr"]["sell_tax_bps"], data["us"]["commission_bps"],
              data["us"]["sec_fee_per_million_usd"], data["us"]["taf_per_share_usd"], data["fx"]["spread_bps"]]
    for rows in tables:
        froms = [r["from"] for r in rows]
        assert froms == sorted(froms) and froms[0] <= "2021-01-01"
        assert all(r.get("src") for r in rows)
    assert "slippage" in data["excluded"] and "slippage_bps" not in data
