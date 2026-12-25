from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header
from redis import Redis
from sqlalchemy.orm import Session

from custody_report_service.auth import hash_api_key
from custody_report_service.config import get_settings
from custody_report_service.database import get_session
from custody_report_service.errors import (
    AuthenticationError,
    PermissionDeniedError,
    RateLimitedError,
)
from custody_report_service.queue import get_fast_redis
from custody_report_service.ratelimit import take_token
from custody_report_service.repositories import api_keys as api_keys_repo


def get_api_key(
    session: Annotated[Session, Depends(get_session)],
    authorization: Annotated[str | None, Header()] = None,
) -> dict:
    if authorization is None:
        raise AuthenticationError("Missing Authorization header")

    scheme, _, raw_key = authorization.partition(" ")
    if scheme != "Bearer" or not raw_key:
        raise AuthenticationError("Authorization header must be 'Bearer <key>'")

    key = api_keys_repo.get_active_by_hash(session, hash_api_key(raw_key))
    if key is None:
        raise AuthenticationError("API key is invalid")
    return key


def enforce_rate_limit(
    key: Annotated[dict, Depends(get_api_key)],
    redis: Annotated[Redis, Depends(get_fast_redis)],
) -> dict:
    settings = get_settings()
    allowed, retry_after = take_token(
        redis,
        f"ratelimit:{key['id']}",
        settings.rate_limit_capacity,
        settings.rate_limit_refill_per_second,
    )
    if not allowed:
        raise RateLimitedError(retry_after)
    return key


def require_scope(scope: str) -> Callable[..., dict]:

    def checker(key: Annotated[dict, Depends(enforce_rate_limit)]) -> dict:
        if scope not in key["scopes"]:
            raise PermissionDeniedError(f"Missing scope: {scope}")
        return key

    return checker
