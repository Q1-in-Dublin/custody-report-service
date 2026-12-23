import httpx
from sqlalchemy.orm import Session

from custody_report_service import webhooks
from custody_report_service.auth import generate_api_key, hash_api_key
from custody_report_service.repositories import api_keys as api_keys_repo

ALLOWED_SCOPES = {"holdings:read", "documents:write"}


def issue_api_key(
    session: Session, name: str, scopes: list[str], webhook_url: str | None = None
) -> tuple[int, str, str | None]:
    unknown = set(scopes) - ALLOWED_SCOPES
    if unknown:
        raise ValueError(f"unknown scopes : {sorted(unknown)}")
    if webhook_url is not None:
        try:
            parsed = httpx.URL(webhook_url)
        except httpx.InvalidURL:
            raise ValueError("webhook url is not a valid url") from None
        if parsed.scheme != "https" or not parsed.host:
            raise ValueError("webhook url must start with https://")

    raw_key = generate_api_key()
    secret = webhooks.generate_secret() if webhook_url else None
    key_id = api_keys_repo.insert_api_key(
        session, name, hash_api_key(raw_key), scopes, webhook_url, secret
    )
    session.commit()
    return key_id, raw_key, secret
