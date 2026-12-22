from sqlalchemy import text
from sqlalchemy.orm import Session

CLAIM_KEY = text("""
    INSERT INTO idempotency_keys (api_key_id, key, request_hash)
    VALUES (:api_key_id, :key, :request_hash)
    ON CONFLICT DO NOTHING
    RETURNING key
""")

GET_KEY = text("""
    SELECT request_hash, response_status, response_body
    FROM idempotency_keys
    WHERE api_key_id = :api_key_id AND key = :key
""")

SAVE_RESPONSE = text("""
    UPDATE idempotency_keys
    SET response_status = :status, response_body = CAST(:body AS JSONB)
    WHERE api_key_id = :api_key_id AND key = :key
    AND request_hash = :request_hash
""")


def claim_key(session: Session, api_key_id: int, key: str, request_hash: str) -> bool:
    row = session.execute(
        CLAIM_KEY,
        {"api_key_id": api_key_id, "key": key, "request_hash": request_hash},
    ).first()
    return row is not None


def get_key(session: Session, api_key_id: int, key: str) -> dict | None:
    row = (
        session.execute(GET_KEY, {"api_key_id": api_key_id, "key": key})
        .mappings()
        .first()
    )
    return dict(row) if row else None


def save_response(
    session: Session,
    api_key_id: int,
    key: str,
    request_hash: str,
    status: int,
    body: str,
) -> None:
    session.execute(
        SAVE_RESPONSE,
        {
            "api_key_id": api_key_id,
            "key": key,
            "request_hash": request_hash,
            "status": status,
            "body": body,
        },
    )
