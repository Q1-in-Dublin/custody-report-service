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
