from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from custody_report_service.auth import hash_api_key
from custody_report_service.database import get_session
from custody_report_service.errors import AuthenticationError, PermissionDeniedError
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


def require_scope(scope: str) -> Callable[..., dict]:
    def checker(key: Annotated[dict, Depends(get_api_key)]) -> dict:
        if scope not in key["scopes"]:
            raise PermissionDeniedError(f"Missing scope: {scope}")
        return key

    return checker
