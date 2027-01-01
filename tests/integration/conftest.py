import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from custody_report_service import storage
from custody_report_service.api import app
from custody_report_service.auth import generate_api_key, hash_api_key
from custody_report_service.database import get_session
from custody_report_service.extraction import ExtractedReport
from custody_report_service.repositories import api_keys as api_keys_repo
from custody_report_service.services import uploads as uploads_service

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def engine():
    if not TEST_DB_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    url = TEST_DB_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    eng = create_engine(url)

    with eng.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE holdings, documents, api_keys, jobs, "
                "job_access, idempotency_keys, webhook_deliveries, review_items "
                "RESTART IDENTITY"
            )
        )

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


class FakeExtractor:
    """Returns the report it was given, without calling a model."""

    report = ExtractedReport(sections=[])

    def extract(self, text: str) -> ExtractedReport:
        return self.report


@pytest.fixture
def extractor():
    return FakeExtractor()


@pytest.fixture
def client(connection, issue_key, monkeypatch, extractor):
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
    monkeypatch.setattr(storage, "get_object", lambda key: stored[key])

    class InlineQueue:
        def enqueue(self, func_path, job_id):
            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as s:
                uploads_service.process_upload(s, job_id, extractor)

    monkeypatch.setattr(uploads_service, "get_queue", lambda: InlineQueue())

    raw_key = issue_key(["holdings:read", "documents:write"])
    yield TestClient(app, headers={"Authorization": f"Bearer {raw_key}"})

    app.dependency_overrides.clear()
