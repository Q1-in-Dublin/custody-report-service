from sqlalchemy import text
from sqlalchemy.orm import Session

from custody_report_service.repositories import jobs as jobs_repo
from custody_report_service.repositories import reviews as reviews_repo


def test_item_waits_for_review_with_the_rows_the_model_read(connection):
    row = {"isin": "US0433218197", "quantity": "433", "price": "18.66"}
    item = {
        "custodian": "BNY",
        "valuation_date": "2026-11-30",
        "reason": "wrong price",
        "rows": [row],
    }

    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        job_id = jobs_repo.insert_job(
            session,
            {"sha256": "x", "custodian": None, "filename": "f", "storage_key": "k"},
        )
        reviews_repo.insert_items(session, job_id, [item])
        saved = session.execute(text("SELECT status, rows FROM review_items")).one()

    assert saved.status == "pending"
    assert saved.rows == [row]
