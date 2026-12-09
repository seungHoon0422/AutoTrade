"""FastAPI 앱. 시작 시 가드레일 파일 검사 + 시세 설정 확인 + 스키마 생성 + 로컬 사용자 보장 + 종목 목록 배경 갱신. 가짜 시세 모드는 별도 DB만 (D34)."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import guardrails, listing
from .db import DEFAULT_DB_PATH, db_path, init_db
from .providers import registry
from .routes import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 가짜 시세 결과가 실제 DB에 섞이지 않게 (runs는 지울 수 없음, D34). init_db() 전에 막는다
    if os.environ.get("AUTOTRADE_PRICES") == "fake" and db_path().resolve() == DEFAULT_DB_PATH.resolve():
        raise RuntimeError("가짜 시세 모드는 AUTOTRADE_DB를 따로 지정해야 합니다 (D34)")
    guardrails.check()  # guardrails/ 파일 모양·as_of·비용 행이 틀리면 시작 실패 (L1b). 읽기만
    registry.check_config()  # 모르는 MARKET_DATA_PROVIDER·허용 밖 TOSS_BASE_URL이면 시작 실패 (D111·D114). 외부 호출 0
    init_db()
    listing.start_background_refresh()  # 종목 목록: 배경에서만, 시작을 막지 않는다 (D68). 가짜 모드면 없음
    yield


app = FastAPI(title="autoTrade API", lifespan=lifespan)
app.include_router(router)
