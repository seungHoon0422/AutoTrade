"""가드레일 읽기 (D21·D29·D30·D135). guardrails/ 의 파일을 읽기만 한다 — 쓰기·수정 없음.

harness_builder·backtest는 이 패키지를 import하지 않는다 (D14·D29). 평가기는 evaluate.py.
파일이 이상하면 GuardrailsError — 앱 시작 때 check()가 먼저 불러 시작을 막는다.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Mapping

import yaml

GUARDRAILS_DIR = Path(__file__).resolve().parents[4] / "guardrails"
DEFAULTS_PATH = GUARDRAILS_DIR / "defaults.yaml"
BACKTEST_PATH = GUARDRAILS_DIR / "backtest.yaml"
UNIVERSE_PATH = GUARDRAILS_DIR / "universe.yaml"
COSTS_PATH = GUARDRAILS_DIR / "costs.yaml"

MARKETS = ("kr", "us")
AS_OF_MAX_DAYS = 7  # as_of = 그 시장의 구간 첫 거래일 → start 이상, 7일 이내 (D136)

# costs.yaml 표 → 행마다 있어야 하는 숫자 칸. 시장별로 쓰는 표 (us는 환전 스프레드 포함, D135)
COST_FIELDS: dict[tuple[str, str], tuple[str, ...]] = {
    ("kr", "commission_bps"): ("buy", "sell"),
    ("kr", "sell_tax_bps"): ("KOSPI", "KOSDAQ"),
    ("us", "commission_bps"): ("buy", "sell"),
    ("us", "sec_fee_per_million_usd"): ("rate",),
    ("us", "taf_per_share_usd"): ("rate", "cap"),
    ("fx", "spread_bps"): ("value",),
}
COST_TABLES: dict[str, tuple[tuple[str, str], ...]] = {
    "kr": (("kr", "commission_bps"), ("kr", "sell_tax_bps")),
    "us": (("us", "commission_bps"), ("us", "sec_fee_per_million_usd"), ("us", "taf_per_share_usd"),
           ("fx", "spread_bps")),
}

# conditions_key에 들어가는 조건 (L1 분석 8절 3번). 바꾸면 모든 키가 바뀐다
KEY_FIELDS = ("engine_version", "market", "window", "capital_krw", "universe_as_of",
              "price_source", "fx_source", "fill", "quantity", "costs_hash")


class GuardrailsError(RuntimeError):
    """guardrails/ 파일이 없거나 모양·값이 틀림. 고치지 않고 멈춘다 (절대 규칙 1)."""


def _load(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise GuardrailsError(f"{path.name}: 읽을 수 없습니다 ({e.__class__.__name__})") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise GuardrailsError(f"{path.name}: 맨 위가 키-값 모양이 아닙니다")
    return data


def _get(data: Any, key: str, where: str) -> Any:
    if not isinstance(data, dict) or key not in data:
        raise GuardrailsError(f"{where}: '{key}' 없음")
    return data[key]


def _day(value: Any, where: str) -> str:
    """YYYY-MM-DD 문자열로. 날짜가 아니면 GuardrailsError."""
    text = str(value)
    try:
        ok = date.fromisoformat(text).isoformat() == text
    except ValueError:
        ok = False
    if not ok:
        raise GuardrailsError(f"{where}: 날짜(YYYY-MM-DD)가 아닙니다 {value!r}")
    return text


def _num(value: Any, where: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise GuardrailsError(f"{where}: 0 이상 숫자가 아닙니다 {value!r}")
    return value


def fingerprint(value: Any) -> str:
    """"sha256:<hex>". 키 순서·공백과 무관한 JSON 기준이라 같은 값 = 같은 지문."""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def locked() -> dict[str, Any]:
    """{mode, loss_limit}. loss_limit 키가 없으면 None."""
    data = _load(DEFAULTS_PATH)
    return {"mode": _get(data, "mode", "defaults.yaml"), "loss_limit": data.get("loss_limit")}


# ── 구간 (backtest.yaml) ─────────────────────────────────────────

def windows() -> list[dict[str, str]]:
    """[{"id", "start", "end"}, ...] 연 단위 구간 (D135). 날짜 순, 겹침·id 중복 없음."""
    rows = _get(_load(BACKTEST_PATH), "windows", "backtest.yaml")
    if not isinstance(rows, list) or not rows:
        raise GuardrailsError("backtest.yaml windows: 구간이 하나 이상 있어야 합니다 (D135)")
    out = []
    for i, w in enumerate(rows):
        where = f"backtest.yaml windows[{i}]"
        wid = _get(w, "id", where)
        if not isinstance(wid, str) or not wid:
            raise GuardrailsError(f"{where}: id는 따옴표 문자열이어야 합니다")
        start, end = _day(_get(w, "start", where), where), _day(_get(w, "end", where), where)
        if start > end:
            raise GuardrailsError(f"{where}: start {start}가 end {end}보다 늦습니다")
        out.append({"id": wid, "start": start, "end": end})
    ids = [w["id"] for w in out]
    if len(set(ids)) != len(ids) or any(a["end"] >= b["start"] for a, b in zip(out, out[1:])):
        raise GuardrailsError("backtest.yaml windows: id 중복이거나 날짜 순이 아니거나 겹칩니다 (D135)")
    return out


def _window(wid: str | None) -> dict[str, str]:
    """wid 생략 = 마지막 구간 (L1e 전까지 지금 엔진이 쓰는 구간, D136)."""
    ws = windows()
    if wid is None:
        return ws[-1]
    for w in ws:
        if w["id"] == wid:
            return w
    raise GuardrailsError(f"backtest.yaml: 구간 {wid!r} 없음")


def _rules() -> dict[str, Any]:
    """{"capital_krw", "fill", "quantity"}. fill·quantity는 엔진 v2(L1d)부터 쓴다."""
    data = _load(BACKTEST_PATH)
    capital = _get(data, "capital_krw", "backtest.yaml")
    if isinstance(capital, bool) or not isinstance(capital, int) or capital <= 0:
        raise GuardrailsError(f"backtest.yaml capital_krw: 양의 정수가 아닙니다 {capital!r}")
    out: dict[str, Any] = {"capital_krw": capital}
    for key in ("fill", "quantity"):
        value = _get(data, key, "backtest.yaml")
        if not isinstance(value, str) or not value:
            raise GuardrailsError(f"backtest.yaml {key}: 문자열이 아닙니다 {value!r}")
        out[key] = value
    return out


def backtest() -> dict[str, Any]:
    """{"period": {"start": str, "end": str}, "capital_krw": int}. 백테스트 평가 조건 (D29).

    여러 구간 실행(L1e) 전까지 지금 엔진은 마지막 구간 하나만 쓴다 (D136).
    """
    last = _window(None)
    return {"period": {"start": last["start"], "end": last["end"]}, "capital_krw": _rules()["capital_krw"]}


# ── 종목 스냅샷 (universe.yaml) ──────────────────────────────────

def universe(market: str, window: str | None = None) -> dict[str, Any]:
    """{"as_of": str, "symbols": [{"code", "name"}, ...]} (파일 순서 = 시가총액 순, D30·D135).

    window 생략 = 마지막 구간. as_of는 그 시장의 구간 첫 거래일이라 start 이상, 7일 이내여야 한다.
    어기거나, code가 따옴표 문자열이 아니거나, 중복·빈 목록이면 GuardrailsError.
    """
    if market not in MARKETS:
        raise GuardrailsError(f"모르는 시장 {market!r}")
    win = _window(window)
    wid, start = win["id"], win["start"]
    where = f"universe.yaml {wid}/{market}"
    snapshots = _get(_load(UNIVERSE_PATH), "snapshots", "universe.yaml")
    snap = _get(_get(snapshots, wid, "universe.yaml snapshots"), market, f"universe.yaml {wid}")
    as_of = _day(_get(snap, "as_of", where), where)
    if not (start <= as_of and date.fromisoformat(as_of) - date.fromisoformat(start) <= timedelta(days=AS_OF_MAX_DAYS)):
        raise GuardrailsError(f"{where} as_of {as_of!r}: 구간 start {start!r} 이후 {AS_OF_MAX_DAYS}일 안이어야 합니다 (D30)")
    symbols = _get(snap, "symbols", where)
    if not isinstance(symbols, list) or not symbols:
        raise GuardrailsError(f"{where}: symbols가 비어 있습니다")
    codes = [_get(s, "code", where) for s in symbols]
    if not all(isinstance(c, str) and c for c in codes):
        raise GuardrailsError(f"{where}: code는 따옴표 문자열이어야 합니다 (D30)")
    if len(set(codes)) != len(codes):
        raise GuardrailsError(f"{where}: code 중복 (D30)")
    return {"as_of": as_of, "symbols": [{"code": s["code"], "name": str(_get(s, "name", where))} for s in symbols]}


# ── 비용 표 (costs.yaml) ─────────────────────────────────────────

def _costs() -> dict[str, Any]:
    """{"tables": {(group, name): [행...]}, "fx_source": str, "excluded": [str, ...]}.
    행 = {"from", 숫자 칸...} (src 메모는 뺌). excluded = 계산에 넣지 않는 것 (화면 표시용 기록, L1e1)."""
    data = _load(COSTS_PATH)
    tables: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for (group, name), fields in COST_FIELDS.items():
        where = f"costs.yaml {group}.{name}"
        rows = _get(_get(data, group, "costs.yaml"), name, f"costs.yaml {group}")
        if not isinstance(rows, list) or not rows:
            raise GuardrailsError(f"{where}: 행이 하나 이상 있어야 합니다")
        out = []
        for i, row in enumerate(rows):
            at = f"{where}[{i}]"
            clean = {"from": _day(_get(row, "from", at), at)}
            clean.update({f: _num(_get(row, f, at), f"{at}.{f}") for f in fields})
            if not row.get("src"):
                raise GuardrailsError(f"{at}: 출처 src 없음 (D135)")
            out.append(clean)
        if any(a["from"] >= b["from"] for a, b in zip(out, out[1:])):
            raise GuardrailsError(f"{where}: from이 날짜 순이 아니거나 중복입니다")
        tables[(group, name)] = out
    fx_source = _get(data["fx"], "source", "costs.yaml fx")
    if not isinstance(fx_source, str) or not fx_source:
        raise GuardrailsError(f"costs.yaml fx.source: 문자열이 아닙니다 {fx_source!r}")
    excluded = _get(data, "excluded", "costs.yaml")
    if not isinstance(excluded, list) or not all(isinstance(x, str) and x for x in excluded) \
            or len(set(excluded)) != len(excluded):
        raise GuardrailsError(f"costs.yaml excluded: 중복 없는 문자열 목록이 아닙니다 {excluded!r}")
    return {"tables": tables, "fx_source": fx_source, "excluded": list(excluded)}


def _table_name(key: tuple[str, str]) -> str:
    return f"fx_{key[1]}" if key[0] == "fx" else key[1]


def cost_rows(market: str, day: str) -> dict[str, dict[str, Any]]:
    """그 날 적용되는 행 하나씩: 표마다 from ≤ day 중 마지막 행.

    kr → {"commission_bps", "sell_tax_bps"}, us → {"commission_bps", "sec_fee_per_million_usd",
    "taf_per_share_usd", "fx_spread_bps"}. 행 = {"from", 숫자 칸...}. 첫 행보다 이른 날이면 GuardrailsError.
    """
    if market not in MARKETS:
        raise GuardrailsError(f"모르는 시장 {market!r}")
    day = _day(day, "cost_rows day")
    tables = _costs()["tables"]
    out = {}
    for key in COST_TABLES[market]:
        rows = [r for r in tables[key] if r["from"] <= day]
        if not rows:
            raise GuardrailsError(f"costs.yaml {key[0]}.{key[1]}: {day}에 적용할 행이 없습니다")
        out[_table_name(key)] = dict(rows[-1])
    return out


def cost_table(market: str, start: str, end: str) -> dict[str, list[dict[str, Any]]]:
    """구간 [start, end] 안 어느 날이든 적용되는 행들 (실행 기록에 남길 사본, 지문 대상)."""
    if market not in MARKETS:
        raise GuardrailsError(f"모르는 시장 {market!r}")
    start, end = _day(start, "cost_table start"), _day(end, "cost_table end")
    tables = _costs()["tables"]
    out = {}
    for key in COST_TABLES[market]:
        rows = tables[key]
        if rows[0]["from"] > start:
            raise GuardrailsError(f"costs.yaml {key[0]}.{key[1]}: {start}에 적용할 행이 없습니다")
        nexts = [r["from"] for r in rows[1:]] + ["9999-12-31"]
        out[_table_name(key)] = [dict(r) for r, nxt in zip(rows, nexts) if r["from"] <= end and nxt > start]
    return out


# ── 조건 묶음과 키 ───────────────────────────────────────────────

def conditions(market: str, window: str | None = None, *, engine_version: int, price_source: str) -> dict[str, Any]:
    """시세 없이 정해지는 계산 조건 묶음 + "costs_table" 사본 + "costs_excluded" + "conditions_key".

    costs_excluded(계산에 넣지 않는 것)는 기록·표시용이라 conditions_key에 넣지 않는다 (KEY_FIELDS 그대로, L1e1).

    엔진 버전·시세 출처는 부르는 쪽(runs)이 넘긴다 — 이 패키지는 backtest·prices를 import하지 않는다.
    """
    win = _window(window)
    rules = _rules()
    table = cost_table(market, win["start"], win["end"])
    costs = _costs()
    cond: dict[str, Any] = {
        "engine_version": engine_version,
        "market": market,
        "window": dict(win),
        "capital_krw": rules["capital_krw"],
        "universe_as_of": universe(market, win["id"])["as_of"],
        "price_source": price_source,
        "fx_source": costs["fx_source"] if market == "us" else None,  # 국내는 환율 없음 (null, 0 아님)
        "fill": rules["fill"],
        "quantity": rules["quantity"],
        "costs_hash": fingerprint(table),
        "costs_table": table,
        "costs_excluded": costs["excluded"],
    }
    cond["conditions_key"] = conditions_key(cond)
    return cond


def conditions_key(cond: Mapping[str, Any]) -> str:
    """KEY_FIELDS만 골라 sha256 (L1 분석 8절 3번). 하나라도 없으면 ValueError. 그 밖의 키는 무시."""
    missing = [f for f in KEY_FIELDS if f not in cond]
    if missing:
        raise ValueError(f"conditions_key: 조건 없음 {missing}")
    return fingerprint({f: cond[f] for f in KEY_FIELDS})


def check() -> None:
    """guardrails/ 전부 읽고 검사. 이상하면 GuardrailsError (앱 시작 때, 외부 호출 0)."""
    locked()
    _rules()
    _costs()
    for w in windows():
        for market in MARKETS:
            universe(market, w["id"])
            cost_table(market, w["start"], w["end"])
