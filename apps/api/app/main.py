"""FastAPI 앱. 시작 시 스키마 생성 + 로컬 사용자 보장."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import init_db
from .routes import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="autoTrade API", lifespan=lifespan)
app.include_router(router)
