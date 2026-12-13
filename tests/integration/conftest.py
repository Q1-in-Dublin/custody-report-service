import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from custody_report_service import storage
from custody_report_service.api import app
from custody_report_service.auth import generate_api_key, hash_api_key
from custody_report_service.database import get_session
from custody_report_service.repositories import api_keys as api_keys_repo

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def engine():
    if not TEST_DB_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    url = TEST_DB_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    eng = create_engine(url)

    with eng.begin() as conn:
        conn.execute(text("TRUNCATE holdings, documents, api_keys RESTART IDENTITY"))

    yield eng
    eng.dispose()


@pytest.fixture
def connection(engine):
    conn = engine.connect()
    transaction = conn.begin()
    yield conn
    transaction.rollback()
    conn.close()


@pytest.fixture
def issue_key(connection):
    def _issue(scopes: list[str]) -> str:
        raw_key = generate_api_key()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
            api_keys_repo.insert_api_key(s, "test", hash_api_key(raw_key), scopes)
            s.commit()
        return raw_key

    return _issue


@pytest.fixture
def client(connection, issue_key, monkeypatch):
    def override_session():
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session

    app.dependency_overrides[get_session] = override_session

    stored = {}
    monkeypatch.setattr(
        storage, "put_object", lambda key, data: stored.update({key: data})
    )

    raw_key = issue_key(["holdings:read", "documents:write"])
    yield TestClient(app, headers={"Authorization": f"Bearer {raw_key}"})

    app.dependency_overrides.clear()
