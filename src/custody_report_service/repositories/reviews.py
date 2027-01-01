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
