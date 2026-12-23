from sqlalchemy import text
from sqlalchemy.orm import Session

GET_ACTIVE_BY_HASH = text("""
    SELECT id, name, scopes
    FROM api_keys
    WHERE key_hash = :key_hash
      AND revoked_at IS NULL
""")

INSERT_API_KEY = text("""
    INSERT INTO api_keys (name, key_hash, scopes, webhook_url, webhook_secret)
    VALUES (:name, :key_hash, :scopes, :webhook_url, :webhook_secret)
    RETURNING id
""")


def insert_api_key(
    session: Session,
    name: str,
    key_hash: str,
    scopes: list[str],
    webhook_url: str | None = None,
    webhook_secret: str | None = None,
) -> int:
    row = session.execute(
        INSERT_API_KEY,
        {
            "name": name,
            "key_hash": key_hash,
            "scopes": scopes,
            "webhook_url": webhook_url,
            "webhook_secret": webhook_secret,
        },
    ).one()
    return row.id


def get_active_by_hash(session: Session, key_hash: str) -> dict | None:
    row = session.execute(GET_ACTIVE_BY_HASH, {"key_hash": key_hash}).mappings().first()
    return dict(row) if row else None
