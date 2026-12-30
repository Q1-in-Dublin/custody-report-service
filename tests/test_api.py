import pytest
from fastapi.testclient import TestClient

from custody_report_service.api import app
from custody_report_service.dependencies import get_api_key
from custody_report_service.errors import (
    DocumentConflictError,
    HoldingNotFoundError,
    InvalidFileFormatError,
)
from custody_report_service.services import holdings as holdings_service
from custody_report_service.services import uploads as uploads_service

client = TestClient(app)


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_list_holdings_returns_page(monkeypatch):
    def fake_page(session, custodian_id, valuation_date, limit, offset):
        return [], 0

    monkeypatch.setattr(holdings_service, "get_holdings_page", fake_page)

    response = client.get("/holdings?limit=5")

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 5, "offset": 0}


def test_limit_above_max_returns_validation_error():
    response = client.get("/holdings?limit=1000")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_missing_holding_returns_404(monkeypatch):
    def fake_get(session, custodian_id, isin, valuation_date):
        raise HoldingNotFoundError("not here")

    monkeypatch.setattr(holdings_service, "get_holding", fake_get)

    response = client.get("/holdings/3/US0000000000/2026-11-30")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "holding_not_found"


def test_upload_rejects_other_file_types():
    response = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("report.txt", b"hello", "text/plain")},
    )

    assert response.status_code == 415


def test_upload_returns_202_with_location(monkeypatch):
    captured = {}

    def fake_upload(session, api_key_id, custodian, filename, data, idempotency_key):
        captured["custodian"] = custodian
        captured["filename"] = filename
        captured["data"] = data
        return {"job_id": 1, "status": "pending"}, 202

    monkeypatch.setattr(uploads_service, "upload_with_idempotency", fake_upload)

    response = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("h.csv", b"custodian,isin\n", "text/csv")},
    )
    assert response.status_code == 202
    assert response.headers["Location"] == "/jobs/1"
    assert response.json() == {"job_id": 1, "status": "pending"}
    assert captured["custodian"] == "Citi"
    assert captured["filename"] == "h.csv"
    assert captured["data"] == b"custodian,isin\n"


def test_duplicate_upload_returns_200(monkeypatch):
    def fake_accept(session, api_key_id, custodian, filename, data, idempotency_key):
        return {"job_id": 1, "status": "done"}, 200

    monkeypatch.setattr(uploads_service, "upload_with_idempotency", fake_accept)

    response = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("h.csv", b"custodian,isin\n", "text/csv")},
    )
    assert response.status_code == 200
    assert response.headers["Location"] == "/jobs/1"


def test_upload_unknown_custodian_returns_422():
    response = client.post(
        "/documents",
        params={"custodian": "Foo"},
        files={"file": ("h.csv", b"a,b\n", "text/csv")},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unknown_custodian"


def test_upload_invalid_file_return_422(monkeypatch):
    def fake_accept(session, api_key_id, custodian, filename, data, idempotency_key):
        raise InvalidFileFormatError("Citi file is missing column: ['CCY]")

    monkeypatch.setattr(uploads_service, "upload_with_idempotency", fake_accept)

    response = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("h.csv", b"a,b\n", "text/csv")},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_file_format"


def test_upload_conflicting_custodian_returns_409(monkeypatch):
    def fake_accept(session, api_key_id, custodian, filename, data, idempotency_key):
        raise DocumentConflictError(
            "This file was already processed as 'Citi', not 'BNY'"
        )

    monkeypatch.setattr(uploads_service, "upload_with_idempotency", fake_accept)
    response = client.post(
        "/documents",
        params={"custodian": "BNY"},
        files={"file": ("h.csv", b"a,b\n", "text/csv")},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "document_conflict"


@pytest.fixture(autouse=True)
def fake_api_key():
    app.dependency_overrides[get_api_key] = lambda: {
        "id": 1,
        "name": "test",
        "scopes": ["holdings:read", "documents:write"],
    }
    yield
    app.dependency_overrides.clear()
