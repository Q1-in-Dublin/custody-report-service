import hashlib
import hmac
import json


def serialize(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def sign(secret: str, timestamp: int, body: str) -> str:
    message = f"{timestamp}.{body}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify(secret: str, timestamp: int, body: str, signature: str) -> bool:
    expected = sign(secret, timestamp, body)
    return hmac.compare_digest(expected, signature)
