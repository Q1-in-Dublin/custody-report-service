from sqlalchemy.orm import Session

from custody_report_service.auth import generate_api_key, hash_api_key
from custody_report_service.repositories import api_keys as api_keys_repo

ALLOWED_SCOPES = {"holdings:read", "documents:write"}


def issue_api_key(session: Session, name: str, scopes: list[str]) -> tuple[int, str]:
    unknown = set(scopes) - ALLOWED_SCOPES

    if unknown:
        raise ValueError(f"unknown scopes : {sorted(unknown)}")
    raw_key = generate_api_key()
    key_id = api_keys_repo.insert_api_key(session, name, hash_api_key(raw_key), scopes)
    session.commit()
    return key_id, raw_key
