import json

from sqlalchemy import text
from sqlalchemy.orm import Session

INSERT_ITEM = text("""
    INSERT INTO review_items (job_id, custodian, valuation_date, reason, rows)
    VALUES (:job_id, :custodian, :valuation_date, :reason, CAST(:rows AS jsonb))
""")


def insert_items(session: Session, job_id: int, items: list[dict]) -> None:
    for item in items:
        session.execute(
            INSERT_ITEM, {**item, "job_id": job_id, "rows": json.dumps(item["rows"])}
        )


LIST_PENDING = text("""
    SELECT r.id, r.job_id, r.custodian, r.valuation_date, r.reason, r.rows,
           r.created_at
    FROM review_items r
    JOIN job_access a ON a.job_id = r.job_id
    WHERE r.status = 'pending' AND a.api_key_id = :api_key_id
    ORDER BY r.id
    LIMIT :limit
""")


def list_pending(session: Session, api_key_id: int, limit: int) -> list[dict]:
    rows = session.execute(LIST_PENDING, {"api_key_id": api_key_id, "limit": limit})
    return [dict(row) for row in rows.mappings()]


RESOLVE_ITEM = text("""
    UPDATE review_items r
    SET status = :status
    FROM job_access a
    WHERE r.id = :item_id
      AND r.status = 'pending'
      AND a.job_id = r.job_id
      AND a.api_key_id = :api_key_id
    RETURNING r.id
""")


def resolve_item(session: Session, item_id: int, api_key_id: int, status: str) -> bool:
    """Close a waiting item. False if it is not this key's or is already closed."""
    params = {"item_id": item_id, "api_key_id": api_key_id, "status": status}
    return session.execute(RESOLVE_ITEM, params).first() is not None
