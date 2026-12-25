import json

from sqlalchemy import text
from sqlalchemy.orm import Session

RECORD_DELIVERIES = text("""
    INSERT INTO webhook_deliveries (job_id, api_key_id, payload)
    SELECT :job_id, k.id, CAST(:payload AS jsonb)
    FROM job_access a
    JOIN api_keys k ON k.id = a.api_key_id
    WHERE a.job_id = :job_id
      AND k.webhook_url IS NOT NULL
      AND k.revoked_at IS NULL
    ON CONFLICT (job_id, api_key_id) DO NOTHING
""")


def record_deliveries(session: Session, job_id: int, payload: dict) -> None:
    session.execute(
        RECORD_DELIVERIES, {"job_id": job_id, "payload": json.dumps(payload)}
    )


CLAIM_DELIVERIES = text("""
    UPDATE webhook_deliveries AS d
    SET attempts = d.attempts + 1,
        next_attempt_at = now() + make_interval(secs => :lease_seconds)
    FROM api_keys k
    WHERE k.id = d.api_key_id
      AND d.id IN (
        SELECT id FROM webhook_deliveries
        WHERE status = 'pending' AND next_attempt_at <= now()
        ORDER BY id
        LIMIT :limit
        FOR UPDATE SKIP LOCKED
    )
    RETURNING d.id, d.payload, d.attempts,
              k.webhook_url, k.webhook_secret, k.revoked_at
""")


def claim_deliveries(session: Session, lease_seconds: int, limit: int) -> list[dict]:
    rows = session.execute(
        CLAIM_DELIVERIES, {"lease_seconds": lease_seconds, "limit": limit}
    ).mappings()
    return [dict(row) for row in rows]
