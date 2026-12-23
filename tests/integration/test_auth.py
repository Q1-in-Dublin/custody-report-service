import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from custody_report_service.api import app
from custody_report_service.services import api_keys as api_keys_service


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


def test_issue_key_with_webhook_stores_a_generated_secret(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        key_id, _, secret = api_keys_service.issue_api_key(
            s, "hooked", ["documents:write"], "https://a.example/hook"
        )

    row = connection.execute(
        text("SELECT webhook_url, webhook_secret FROM api_keys WHERE id = :id"),
        {"id": key_id},
    ).one()
    assert secret.startswith("whsec_")
    assert row.webhook_secret == secret
    assert row.webhook_url == "https://a.example/hook"


def test_issue_key_without_webhook_has_no_secret(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        _, _, secret = api_keys_service.issue_api_key(s, "plain", ["documents:write"])

    assert secret is None


def test_issue_key_rejects_a_plain_http_webhook(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        with pytest.raises(ValueError):
            api_keys_service.issue_api_key(
                s, "unsafe", ["documents:write"], "http://a.example/hook"
            )


def test_issue_key_rejects_a_malformed_webhook_url(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        with pytest.raises(ValueError):
            api_keys_service.issue_api_key(
                s, "broken", ["documents:write"], "https://example.com:bad/hook"
            )
