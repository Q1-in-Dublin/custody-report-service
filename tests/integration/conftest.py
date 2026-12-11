import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from custody_report_service import storage
from custody_report_service.api import app
from custody_report_service.database import get_session

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def engine():
    if not TEST_DB_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    url = TEST_DB_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    eng = create_engine(url)
    yield eng
    eng.dispose()


@pytest.fixture
def client(engine, monkeypatch):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE holdings, documents RESTART IDENTITY"))

    def override_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session

    stored = {}
    monkeypatch.setattr(
        storage, "put_object", lambda key, data: stored.update({key: data})
    )

    yield TestClient(app)

    app.dependency_overrides.clear()
