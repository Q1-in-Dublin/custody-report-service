from fastapi.testclient import TestClient
from sqlalchemy import text

from custody_report_service.api import app


def bearer(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def test_missing_header_returns_401(client):
    response = TestClient(app).get("/holdings")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_malformed_header_returns_401(client):
    response = client.get("/holdings", headers={"Authorization": "Token abc"})

    assert response.status_code == 401


def test_unknown_key_returns_401(client):
    response = client.get("/holdings", headers=bearer("crs_not_a_real_key"))

    assert response.status_code == 401


def test_revoked_key_returns_401(client, issue_key, connection):
    key = issue_key(["holdings:read"])
    connection.execute(text("UPDATE api_keys SET revoked_at = now()"))

    response = client.get("/holdings", headers=bearer(key))

    assert response.status_code == 401


def test_key_without_scope_returns_403(client, issue_key):
    key = issue_key(["holdings:read"])

    response = client.post(
        "/documents",
        params={"custodian": "Citi"},
        files={"file": ("a.csv", b"x", "text/csv")},
        headers=bearer(key),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "insufficient_scope"


def test_key_with_scope_returns_200(client, issue_key):
    key = issue_key(["holdings:read"])

    response = client.get("/holdings", headers=bearer(key))

    assert response.status_code == 200
