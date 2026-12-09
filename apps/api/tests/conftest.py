"""라우트 테스트 픽스처 (D20). 테스트마다 빈 임시 DB — 실제 DB 파일은 건드리지 않는다.
설정은 실제 apps/api/.env(사용자 키)를 읽지 않게 빈 임시 경로로 돌린다 → 테스트에서 외부 호출 0."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import board, listing, sectors, stocks
from app.providers import config, registry


@pytest.fixture(autouse=True)
def _no_user_env(tmp_path, monkeypatch):
    for name in ("TOSS_CLIENT_ID", "TOSS_CLIENT_SECRET", "TOSS_BASE_URL", "MARKET_DATA_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / "no.env")
    monkeypatch.setattr(listing, "_FILE_LISTINGS", {})
    registry.reset()
    stocks.clear_cache()
    board.clear_cache()
    sectors.clear()
    yield
    registry.reset()
    stocks.clear_cache()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "test.db"))  # db_path()가 연결마다 읽음
    monkeypatch.setenv("AUTOTRADE_PRICES", "fake")  # 라우트 테스트는 기본으로 가짜 시세 (D34)
    with TestClient(app) as c:  # with → lifespan → init_db()
        yield c
