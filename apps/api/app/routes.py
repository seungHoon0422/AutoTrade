"""API: POST /api/onboarding, GET /api/agent, GET /api/agent/harness, POST /api/runs, GET /api/runs/latest,
GET /api/runs/{id}, GET /api/proposals/latest, POST /api/proposals/{id}/reject·/validate·/approve,
PUT /api/settings/auto-apply, GET /api/agent/history, POST /api/agent/rollback,
GET /api/stocks/search, GET /api/stocks/{market}/{code}, GET /api/home, GET /api/market, GET /api/market/{code}, GET /api/board, GET /api/board/preview (D8·D11·D12·D13·D16~D19·D21·D32·D39·D42·D51·D53·D54·D55·D56·D62·D63·D69·D70·D41).
S11 부가 패널(D112): GET /api/stocks/{market}/{code}/live·/info·/investors, GET /api/market/live?codes=.
S12 상세 패널: GET /api/stocks/{market}/{code}/book (호가·체결, S12e)·/activity (일별 동향 4종, S12f)·/sectors (섹터, S12g)."""
from __future__ import annotations

import json
import logging
import sqlite3
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt

from . import backtest, board, chart, guardrails, harness_builder, listing, market, prices, proposals, runs, sectors, stocks, user_settings, versions
from .db import LOCAL_USER_ID, connect, utc_now
from .providers.base import aware
from .providers.registry import Registry, get_registry

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)


def current_user_id() -> int:
    """로그인 도입 시 이 함수만 교체한다 (D12)."""
    return LOCAL_USER_ID


class OnboardingIn(BaseModel):
    experience: Literal["beginner", "intermediate", "expert"]
    risk: Literal["conservative", "balanced", "aggressive"]
    market: Literal["kr", "us"]


def _current_agent(
    conn: sqlite3.Connection, user_id: int, with_files: bool = False
) -> dict[str, Any] | None:
    """최신 버전 한 행만 읽는다. profile·basis는 생성 시점 스냅샷(meta)에서만 (D16·D17)."""
    row = conn.execute(
        """
        SELECT version, created_at, files, meta FROM harness_versions
        WHERE user_id = ?
        ORDER BY version DESC LIMIT 1
        """,
        (user_id,),
    ).fetchone()
    if row is None:
        return None
    files = json.loads(row["files"])
    meta = json.loads(row["meta"])
    agent: dict[str, Any] = {
        "version": row["version"],
        "created_at": row["created_at"],
        "profile": meta["profile"],
        "key_values": harness_builder.key_values(files),  # 저장된 strategy.yaml에서
        "basis": meta["basis"],  # 저장값. harness_builder.basis() 재계산 금지
    }
    diag = conn.execute(
        """
        SELECT version, created_at, files FROM harness_versions
        WHERE user_id = ? AND source = 'onboarding'
        ORDER BY version DESC LIMIT 1
        """,
        (user_id,),
    ).fetchone()
    if diag is not None:  # 진단이 만든 버전. 진단 결과 화면은 이 값으로 그린다 (기본 + 조정 = 결과)
        agent["diagnosis"] = {
            "version": diag["version"],
            "created_at": diag["created_at"],
            "key_values": harness_builder.key_values(json.loads(diag["files"])),
        }
    if with_files:
        agent["files"] = files  # DB 저장 텍스트 그대로 (D19)
    return agent


@router.get("/agent")
def get_agent(user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    conn = connect()
    try:
        return {"agent": _current_agent(conn, user_id)}
    finally:
        conn.close()


LAST_CHANGE_KEYS = ("version", "created_at", "source", "by", "changes", "rollback_to")


def _optional(name: str, fn: Any) -> Any:
    """홈의 부가 정보: 예외면 그 키만 null + log (D56·D75와 같은 이유)."""
    try:
        return fn()
    except Exception:
        log.exception("home %s failed", name)
        return None


def _last_change(conn: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
    """지금 버전의 이력 한 줄에서 홈에 쓰는 키만. 진단뿐이면 None."""
    items = versions.history(conn, user_id)
    if not items or items[0]["source"] == "onboarding":
        return None
    return {k: items[0][k] for k in LAST_CHANGE_KEYS}


@router.get("/home")
def get_home(
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """홈 = 읽기 API 하나 (S8, D41). 기존 조회 함수 재사용, 쓰기 없음.
    agent·settings·run·conditions 예외 → 500. equity·proposal·last_change 예외 → 그 키만 null."""
    conn = connect()
    try:
        agent = _current_agent(conn, user_id)
        if agent is None:
            return {"agent": None, "settings": {"auto_apply": False}, "run": None, "conditions": None,
                    "equity": None, "proposal": None, "last_change": None}
        auto_apply = user_settings.auto_apply_enabled(conn, user_id)
        run = runs.latest(conn, user_id, source.name)  # same_conditions: 시세 없이 키 비교만 (L1e3)
        conditions = guardrails.backtest()
        equity = None if run is None else _optional("equity", lambda: runs.equity_of(conn, user_id, run["id"]))
        return {
            "agent": agent,
            "settings": {"auto_apply": auto_apply},
            "run": run,
            "conditions": conditions,
            "equity": equity,
            "proposal": _optional("proposal", lambda: proposals.latest(conn, user_id, source.name)),
            "last_change": _optional("last_change", lambda: _last_change(conn, user_id)),
        }
    finally:
        conn.close()


@router.get("/agent/harness")
def get_harness(user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    """현재 버전 + 파일 원문 + 잠긴 설정, 형제 키로 사용자 설정. 미진단이면 harness null (D11·D19·D21·D55)."""
    conn = connect()
    try:
        harness = _current_agent(conn, user_id, with_files=True)
        auto_apply = user_settings.auto_apply_enabled(conn, user_id)
    finally:
        conn.close()
    if harness is not None:
        harness["locked"] = guardrails.locked()  # guardrails/defaults.yaml 읽기 전용
    return {"harness": harness, "settings": {"auto_apply": auto_apply}}


@router.get("/agent/history")
def get_history(user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    """변경 이력: 규칙이 실제로 바뀐 버전만 최신순. 에이전트 없으면 [] (S6a, D56). 읽기만."""
    conn = connect()
    try:
        items = versions.history(conn, user_id)
        for item in items:
            proposal_id = item.pop("proposal_id")
            item["proposal"] = (
                None if proposal_id is None else proposals.for_history(conn, user_id, proposal_id)
            )
        return {"versions": items}
    finally:
        conn.close()


class RollbackIn(BaseModel):
    """규칙을 바꾸는 입력이라 뜻이 하나여야 한다: "1"·true·키 누락·다른 키 → 422 (D63과 같은 이유)."""
    model_config = ConfigDict(extra="forbid")
    to_version: StrictInt


@router.post("/agent/rollback", status_code=201)
def post_rollback(body: RollbackIn, user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    """되돌리기: 대상 버전 files 그대로 새 버전 (S6b, D8·D54). 사용자가 누를 때만.
    409 no_agent / invalid_target(없는 버전, 지금 버전) / no_change(files가 지금과 같음)."""
    conn = connect()
    try:
        if versions.current(conn, user_id) is None:
            raise HTTPException(status_code=409, detail="no_agent")
        try:
            versions.rollback(conn, user_id, body.to_version)
        except versions.InvalidTarget:
            raise HTTPException(status_code=409, detail="invalid_target") from None
        except versions.NoChange:
            raise HTTPException(status_code=409, detail="no_change") from None
        return {"agent": _current_agent(conn, user_id)}
    finally:
        conn.close()


class AutoApplyIn(BaseModel):
    """승인 장치를 끄는 입력이라 뜻이 하나여야 한다: "true"·1·키 누락·다른 키 → 422 (D63)."""
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


@router.put("/settings/auto-apply")
def put_auto_apply(body: AutoApplyIn, user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    """자동 적용 스위치. 스위치를 바꾸는 유일한 길 (D24·D55·D66). 같은 값이면 기록 없이 200.
    409 no_agent (D62)."""
    conn = connect()
    try:
        exists = conn.execute(
            "SELECT 1 FROM harness_versions WHERE user_id = ? LIMIT 1", (user_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=409, detail="no_agent")
        enabled = user_settings.set_auto_apply(conn, user_id, body.enabled)
        return {"settings": {"auto_apply": enabled}}
    finally:
        conn.close()


@router.post("/onboarding", status_code=201)
def post_onboarding(body: OnboardingIn, user_id: int = Depends(current_user_id)) -> dict[str, Any]:
    profile = body.model_dump()
    files = harness_builder.build_files(profile)
    meta = {"profile": profile, "basis": harness_builder.basis(profile)}  # 생성 시점 스냅샷 (D16)
    conn = connect()
    try:
        exists = conn.execute(
            "SELECT 1 FROM harness_versions WHERE user_id = ? LIMIT 1", (user_id,)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="agent_exists")
        try:
            with conn:  # 한 트랜잭션: 현재 프로필 UPDATE + v1 INSERT (응답 profile은 meta에서)
                conn.execute(
                    "UPDATE users SET experience = ?, risk = ?, market = ? WHERE id = ?",
                    (profile["experience"], profile["risk"], profile["market"], user_id),
                )
                conn.execute(
                    """
                    INSERT INTO harness_versions
                      (user_id, version, parent_id, source, files, meta, created_at)
                    VALUES (?, 1, NULL, 'onboarding', ?, ?, ?)
                    """,
                    (
                        user_id,
                        json.dumps(files, ensure_ascii=False, sort_keys=True),
                        json.dumps(meta, ensure_ascii=False, sort_keys=True),
                        utc_now(),
                    ),
                )
        except sqlite3.IntegrityError:  # 동시 요청으로 v1이 먼저 생긴 경우
            raise HTTPException(status_code=409, detail="agent_exists") from None
        return {"agent": _current_agent(conn, user_id)}
    finally:
        conn.close()


def _mismatch(e: prices.CacheMismatch) -> HTTPException:
    """저장해 둔 시세(캐시 파일)가 기록과 다름 → 503 prices_mismatch. 파일 이름·사유는 서버 로그에만 (L1e3)."""
    log.warning("price cache mismatch: %s", e)
    return HTTPException(status_code=503, detail="prices_mismatch")


@router.post("/runs", status_code=201)
def post_run(
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """동기 실행. 매번 새로 계산해 새 행 (D32). 실패하면 runs·캐시 저장 0.
    503 prices_unavailable / 503 prices_mismatch(저장해 둔 시세가 기록과 다름, 다시 해도 안 풀림. L1e3).

    run 커밋 뒤 별도 트랜잭션으로 제안 생성 (D51). 제안이 안 생기거나 실패해도 run 응답은 그대로.
    """
    conn = connect()
    try:
        try:
            run = runs.execute(conn, user_id, source)
        except runs.NoAgent:
            raise HTTPException(status_code=409, detail="no_agent") from None
        except backtest.StrategyError:
            raise HTTPException(status_code=409, detail="strategy_invalid") from None
        except prices.CacheMismatch as e:
            raise _mismatch(e) from None
        except prices.PriceError:
            raise HTTPException(status_code=503, detail="prices_unavailable") from None
        try:
            proposals.after_run(conn, user_id, run["id"], source)
        except Exception:  # 예상 밖 오류도 run을 실패로 만들지 않는다
            log.exception("proposal after_run failed (run %s)", run["id"])
        return {"run": run}
    finally:
        conn.close()


@router.get("/runs/latest")
def get_latest_run(
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """최근 실행 + 지금 평가 조건(결과 없을 때 h2용). 실행이 없으면 run null (D11·D32)."""
    conn = connect()
    try:
        run = runs.latest(conn, user_id, source.name)
    finally:
        conn.close()
    return {"run": run, "conditions": guardrails.backtest()}


@router.get("/runs/{run_id}")
def get_run(
    run_id: int,
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """그 실행 하나. 없거나 내 것 아니면 run null (D39). /runs/latest 뒤에 둔다."""
    conn = connect()
    try:
        return {"run": runs.by_id(conn, user_id, run_id, source.name)}
    finally:
        conn.close()


@router.get("/proposals/latest")
def get_latest_proposal(
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """가장 최근 제안 1건 (상태 무관), 없으면 null (D11·D56). same_conditions: 시세 없이 키 비교만."""
    conn = connect()
    try:
        return {"proposal": proposals.latest(conn, user_id, source.name)}
    finally:
        conn.close()


@router.post("/proposals/{proposal_id}/reject")
def post_reject_proposal(
    proposal_id: int,
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """거절. 규칙은 그대로. 계산 조건이 바뀐 제안도 거절은 된다. 404 proposal_not_found / 409 not_open (D56)."""
    conn = connect()
    try:
        try:
            return {"proposal": proposals.reject(conn, user_id, proposal_id, source.name)}
        except proposals.ProposalNotFound:
            raise HTTPException(status_code=404, detail="proposal_not_found") from None
        except proposals.NotOpen:
            raise HTTPException(status_code=409, detail="not_open") from None
    finally:
        conn.close()


@router.post("/proposals/{proposal_id}/validate", status_code=201)
def post_validate_proposal(
    proposal_id: int,
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """검증: 같은 기간·금액·종목 후보로 제안대로 다시 계산 (D53). 실패하면 runs 저장 0.
    404 proposal_not_found / 409 not_open·already_validated·conditions_changed·strategy_invalid /
    503 prices_unavailable·prices_mismatch."""
    conn = connect()
    try:
        try:
            return {"proposal": proposals.validate(conn, user_id, proposal_id, source)}
        except proposals.ProposalNotFound:
            raise HTTPException(status_code=404, detail="proposal_not_found") from None
        except proposals.NotOpen:
            raise HTTPException(status_code=409, detail="not_open") from None
        except proposals.AlreadyValidated:
            raise HTTPException(status_code=409, detail="already_validated") from None
        except runs.ConditionsChanged:
            raise HTTPException(status_code=409, detail="conditions_changed") from None
        except backtest.StrategyError:
            raise HTTPException(status_code=409, detail="strategy_invalid") from None
        except prices.CacheMismatch as e:
            raise _mismatch(e) from None
        except prices.PriceError:
            raise HTTPException(status_code=503, detail="prices_unavailable") from None
    finally:
        conn.close()


@router.post("/proposals/{proposal_id}/approve")
def post_approve_proposal(
    proposal_id: int,
    user_id: int = Depends(current_user_id),
    source: prices.PriceSource = Depends(prices.price_source),
) -> dict[str, Any]:
    """승인 → 새 버전 (D42·D54). 404 proposal_not_found / 409 not_open·conditions_changed·not_validated·stale.
    conditions_changed = 근거 실행의 계산 조건이 지금과 다름 (시세 없이 키 비교만, 옛 검증 숫자로 바꾸지 않게)."""
    conn = connect()
    try:
        try:
            proposal = proposals.approve(conn, user_id, proposal_id, source.name)
        except proposals.ProposalNotFound:
            raise HTTPException(status_code=404, detail="proposal_not_found") from None
        except proposals.NotOpen:
            raise HTTPException(status_code=409, detail="not_open") from None
        except runs.ConditionsChanged:
            raise HTTPException(status_code=409, detail="conditions_changed") from None
        except proposals.NotValidated:
            raise HTTPException(status_code=409, detail="not_validated") from None
        except proposals.Stale:
            raise HTTPException(status_code=409, detail="stale") from None
        return {"proposal": proposal, "agent": _current_agent(conn, user_id)}
    finally:
        conn.close()


@router.get("/stocks/search")
def search_stocks(
    q: str = Query("", max_length=40),
    source: listing.ListingSource = Depends(listing.listing_source),
) -> dict[str, Any]:
    """종목 찾기 (D69). 빈 q → []. 최대 20, 글자 일치 순서만. 목록 파일이 없으면 503 listing_unavailable."""
    try:
        return {"results": listing.search(source, q)}
    except listing.ListingUnavailable:
        raise HTTPException(status_code=503, detail="listing_unavailable") from None


def _panel(fn: Any, *args: Any) -> dict[str, Any] | None:
    """부가 패널: 목록 파일이 없으면 unavailable (D56·D112). 형식 틀림·목록에 없음 → None."""
    try:
        return fn(*args)
    except listing.ListingUnavailable:
        return stocks.panel("unavailable")


@router.get("/stocks/{market}/{code}/live")
def get_stock_live(
    market: Literal["kr", "us"],
    code: str,
    tail: str | None = Query(None, max_length=40),
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """지금 가격 (S11a·S11c): 현재가·기준 시각·장 상태·전날 대비·오늘 봉. 늘 200, 없는 종목 → live null.
    tail=<마지막 분봉 시각 ISO>(1일 화면, S12c·D122) → data.minutes = 그 시각 이후 분봉. 시간대 없는 값은 무시."""
    return {"live": _panel(stocks.stock_live, source, registry, market, code, aware(tail))}


@router.get("/stocks/{market}/{code}/info")
def get_stock_info(
    market: Literal["kr", "us"],
    code: str,
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """종목 정보 (S11b). 늘 200, 없는 종목 → info null."""
    return {"info": _panel(stocks.info, source, registry, market, code)}


@router.get("/stocks/{market}/{code}/investors")
def get_stock_investors(
    market: Literal["kr", "us"],
    code: str,
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """투자자별 매매 (S11g). 늘 200, 없는 종목 → investors null. 미국 = unsupported(외부 호출 0)."""
    return {"investors": _panel(stocks.investors, source, registry, market, code)}


@router.get("/stocks/{market}/{code}/book")
def get_stock_book(
    market: Literal["kr", "us"],
    code: str,
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """호가·최근 체결 (S12e, D124). 늘 200, 없는 종목 → book null. 키 없음 = not_connected(외부 호출 0)."""
    return {"book": _panel(stocks.book, source, registry, market, code)}


@router.get("/stocks/{market}/{code}/activity")
def get_stock_activity(
    market: Literal["kr", "us"],
    code: str,
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """일별 동향 4종 (S12f, D125): {program, short, credit, lending} 패널. 늘 200, 없는 종목 → activity null.
    목록 파일이 없으면 4칸 모두 unavailable. 미국 = unsupported(외부 호출 0)."""
    try:
        return {"activity": stocks.activity(source, registry, market, code)}
    except listing.ListingUnavailable:
        return {"activity": {k: stocks.panel("unavailable") for k in stocks.ACTIVITY_KINDS}}


@router.get("/stocks/{market}/{code}/sectors")
def get_stock_sectors(
    market: Literal["kr", "us"],
    code: str,
    prices: bool = False,
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """섹터 (S12g, D126). 늘 200, 없는 종목 → sectors null. prices=1(펼친 목록)일 때만 목록 종목 현재가(60초).
    저장본이 아직 없으면 unavailable(그 시장 첫 요청 때 배경 저장 시작)."""
    return {"sectors": _panel(sectors.panel, source, registry, market, code, prices)}


@router.get("/stocks/{market}/{code}", response_model=None)
def get_stock(
    market: Literal["kr", "us"],
    code: str,
    rng: Literal["1d", "1m", "3m", "6m", "1y", "3y", "5y"] = Query("1y", alias="range"),
    interval: Literal["d", "w", "m"] = Query("d"),
    user_id: int = Depends(current_user_id),
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any] | JSONResponse:
    """종목 화면 하나 = 읽기 API 하나 (D19·D70). 형식 틀림·목록에 없음 → stock null (D11).
    503 listing_unavailable / 503 prices_unavailable(+ stock 기본값: 이름을 띄울 수 있게).
    기간·봉 조합 밖(주봉 3m~, 월봉 1y~)은 422 (D82)."""
    if not chart.allowed(rng, interval):
        raise HTTPException(status_code=422, detail="range_interval")
    try:
        stock = stocks.view(connect, user_id, source, registry, market, code, rng, interval)
    except listing.ListingUnavailable:
        raise HTTPException(status_code=503, detail="listing_unavailable") from None
    except stocks.PricesUnavailable as e:
        return JSONResponse(
            status_code=503, content={"detail": "prices_unavailable", "stock": stocks.basics(e.listed)}
        )
    return {"stock": stock}


@router.get("/board")
def get_board(
    market: Literal["kr", "us"] = Query("kr"),
    sort: Literal["amount", "volume", "gainers", "losers", "cap"] = Query("amount"),
    user_id: int = Depends(current_user_id),
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """종목 메인 표 (S10b, D93~D99). 늘 200: state ok·not_connected(키 없음, 외부 호출 0)·unavailable.
    형제 키 experience: 미리보기 차트 모양의 기본값(D91과 같은 규칙)."""
    data = board.view(source, registry, market, sort)
    experience = "beginner"
    try:
        conn = connect()
        try:
            experience = stocks.experience(conn, user_id)
        finally:
            conn.close()
    except Exception:
        pass  # 부가 정보 (D56)
    return {**data, "experience": experience}


@router.get("/board/preview")
def get_board_preview(
    market: Literal["kr", "us"] = Query("kr"),
    code: str = Query("", max_length=12),
    source: listing.ListingSource = Depends(listing.listing_source),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any]:
    """미리보기 (D101): 지금 표 캐시 행에 있는 코드만, 아니면 null(외부 호출 0). 시세 실패도 null(화면은 차트 자리만 빔)."""
    try:
        return {"preview": board.preview(source, registry, market, code)}
    except Exception:
        return {"preview": None}


@router.get("/market")
def get_market(registry: Registry = Depends(get_registry)) -> dict[str, Any]:
    """시장 칸 6개 (D86·D87). 늘 200, 순서 고정. 칸마다 실패면 그 칸만 error."""
    return {"items": market.items(registry)}


@router.get("/market/live")
def get_market_live(codes: str = Query("", max_length=60), registry: Registry = Depends(get_registry)) -> dict[str, Any]:
    """시장 칸 지금 값만 (S11e). 표에 있는 코드만, 없는 코드는 빠짐(외부 호출 0)."""
    return {"items": market.lives(registry, [c for c in codes.split(",") if c])}


@router.get("/market/{code}", response_model=None)
def get_market_index(
    code: str,
    rng: Literal["1d", "1m", "3m", "6m", "1y", "3y", "5y"] = Query("1y", alias="range"),
    interval: Literal["d", "w", "m"] = Query("d"),
    user_id: int = Depends(current_user_id),
    registry: Registry = Depends(get_registry),
) -> dict[str, Any] | JSONResponse:
    """지수 화면 하나 (D86). 표에 없는 코드 → index null, 외부 호출 0 (D11·D76). 조합 밖 422 (D82).
    503 prices_unavailable(+ index 기본값: 이름을 띄울 수 있게)."""
    if not chart.allowed(rng, interval):
        raise HTTPException(status_code=422, detail="range_interval")
    try:
        index = market.view(connect, user_id, registry, code, rng, interval)
    except market.PricesUnavailable as e:
        return JSONResponse(
            status_code=503, content={"detail": "prices_unavailable", "index": market.basics(e.entry)}
        )
    return {"index": index}
