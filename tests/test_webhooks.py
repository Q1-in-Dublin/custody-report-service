from contextlib import asynccontextmanager

import anyio
import httpx

from custody_report_service import webhooks
from custody_report_service.webhooks import send_webhook, serialize, sign, verify

SECRET = "not-a-real-secret"


def fake_stream(status_code=200, error=None):
    sent = {}

    @asynccontextmanager
    async def stream(self, method, url, content, headers, timeout):
        sent.update(
            method=method, url=url, content=content, headers=headers, timeout=timeout
        )
        if error is not None:
            raise error
        yield httpx.Response(status_code)

    return stream, sent


def test_serialize_ignores_key_order():
    a = serialize({"status": "done", "job_id": 7})
    b = serialize({"job_id": 7, "status": "done"})
    assert a == b


def test_verify_accepts_a_valid_signature():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    assert verify(SECRET, 1798054380, body, signature) is True


def test_verify_rejects_a_changed_body():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    tampered = serialize({"job_id": 7, "status": "processing"})
    assert verify(SECRET, 1798054380, tampered, signature) is False


def test_verify_rejects_a_different_timestamp():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    assert verify(SECRET, 1798054381, body, signature) is False


def test_verify_rejects_a_wrong_secret():
    body = serialize({"job_id": 7, "status": "done"})
    signature = sign(SECRET, 1798054380, body)
    assert verify("not-a-real-other-secret", 1798054380, body, signature) is False


def test_send_webhook_posts_a_signed_body(monkeypatch):
    post, sent = fake_stream(200)
    monkeypatch.setattr(webhooks.httpx.AsyncClient, "stream", post)

    ok = send_webhook("https://a.example/hook", SECRET, {"job_id": 7, "status": "done"})

    assert ok is True
    assert sent["method"] == "POST"
    ts = int(sent["headers"]["X-Webhook-Timestamp"])
    assert verify(SECRET, ts, sent["content"], sent["headers"]["X-Webhook-Signature"])
    assert sent["timeout"] == webhooks.TIMEOUT_SECONDS


def test_send_webhook_returns_false_on_server_error(monkeypatch):
    post, _ = fake_stream(500)
    monkeypatch.setattr(webhooks.httpx.AsyncClient, "stream", post)

    assert send_webhook("https://a.example/hook", SECRET, {"job_id": 7}) is False


def test_send_webhook_returns_false_when_unreachable(monkeypatch):
    post, _ = fake_stream(error=httpx.ConnectError("connection refused"))
    monkeypatch.setattr(webhooks.httpx.AsyncClient, "stream", post)

    assert send_webhook("https://a.example/hook", SECRET, {"job_id": 7}) is False


def test_send_webhook_does_not_log_url_secrets(monkeypatch, caplog):
    secret_url = "https://user:p4ssw0rd@acme.example/hook?token=abc123"
    stream, _ = fake_stream(error=httpx.ConnectError(f"cannot reach {secret_url}"))
    monkeypatch.setattr(webhooks.httpx.AsyncClient, "stream", stream)

    send_webhook(secret_url, SECRET, {"job_id": 7})

    assert "acme.example" in caplog.text
    assert "p4ssw0rd" not in caplog.text
    assert "_host" not in caplog.text


def test_send_webhook_stops_at_the_deadline(monkeypatch, caplog):
    @asynccontextmanager
    async def slow_stream(self, method, url, content, headers, timeout):
        await anyio.sleep(1)
        yield httpx.Response(200)

    monkeypatch.setattr(webhooks, "DEADLINE_SECONDS", 0.05)
    monkeypatch.setattr(webhooks.httpx.AsyncClient, "stream", slow_stream)

    assert send_webhook("https://a.example/hook", SECRET, {"job_id": 7}) is False
    assert "TimeoutError" in caplog.text
