"""라우트 테스트 픽스처 (D20). 테스트마다 빈 임시 DB — 실제 DB 파일은 건드리지 않는다."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOTRADE_DB", str(tmp_path / "test.db"))  # db_path()가 연결마다 읽음
    with TestClient(app) as c:  # with → lifespan → init_db()
        yield c
