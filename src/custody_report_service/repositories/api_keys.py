from sqlalchemy import text
from sqlalchemy.orm import Session

INSERT_API_KEY = text("""
    INSERT INTO api_keys (name, key_hash, scopes)
    VALUES (:name, :key_hash, :scopes)
    RETURNING id
""")

GET_ACTIVE_BY_HASH = text("""
    SELECT id, name, scopes
    FROM api_keys
    WHERE key_hash = :key_hash
      AND revoked_at IS NULL
""")


def insert_api_key(
    session: Session, name: str, key_hash: str, scopes: list[str]
) -> int:
    row = session.execute(
        INSERT_API_KEY,
        {"name": name, "key_hash": key_hash, "scopes": scopes},
    ).one()
    return row.id


def get_active_by_hash(session: Session, key_hash: str) -> dict | None:
    row = session.execute(GET_ACTIVE_BY_HASH, {"key_hash": key_hash}).mappings().first()
    return dict(row) if row else None
