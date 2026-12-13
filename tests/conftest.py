from __future__ import annotations

import os
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["ENABLE_MOCK_LLM"] = "true"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["JWT_SECRET"] = "test-jwt-secret-key-at-least-32-bytes-long"

from app.core.config import get_settings
from app.core.database import Base, get_engine, reset_engine
from app.main import create_app


@pytest.fixture(scope="session")
def test_db_path() -> Generator[str, None, None]:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name
    yield db_path
    if os.path.exists(db_path):
        try:
            os.remove(db_path)
        except OSError:
            pass


@pytest.fixture(scope="function")
def client(test_db_path: str) -> Generator[TestClient, None, None]:
    get_settings.cache_clear()
    os.environ["DATABASE_URL"] = f"sqlite:///{test_db_path}"
    reset_engine(f"sqlite:///{test_db_path}")
    engine = get_engine()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    app = create_app()
    with TestClient(app) as c:
        yield c
