import hashlib
import hmac
import json
import logging
import secrets
import time

import anyio
import httpx

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 5
DEADLINE_SECONDS = 10
SECRET_PREFIX = "whsec_"


def generate_secret() -> str:
    return SECRET_PREFIX + secrets.token_urlsafe(32)


def serialize(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def sign(secret: str, timestamp: int, body: str) -> str:
    message = f"{timestamp}.{body}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify(secret: str, timestamp: int, body: str, signature: str) -> bool:
    expected = sign(secret, timestamp, body)
    return hmac.compare_digest(expected, signature)


def _host(url: str) -> str:
    try:
        return httpx.URL(url).host
    except httpx.InvalidURL:
        return "<invalid url>"


async def _post(url: str, body: str, headers: dict) -> tuple[bool, int]:

    with anyio.fail_after(DEADLINE_SECONDS):
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST", url, content=body, headers=headers, timeout=TIMEOUT_SECONDS
            ) as response:
                return response.is_success, response.status_code


def send_webhook(url: str, secret: str, payload: dict) -> bool:
    body = serialize(payload)
    timestamp = int(time.time())
    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Timestamp": str(timestamp),
        "X-Webhook-Signature": sign(secret, timestamp, body),
    }
    try:
        ok, status = anyio.run(_post, url, body, headers)

    except (httpx.HTTPError, TimeoutError) as exc:
        logger.warning("webhook to %s failed: %s", _host(url), type(exc).__name__)
        return False
    if not ok:
        logger.warning("webhook to %s returned %s", _host(url), status)
    return ok
