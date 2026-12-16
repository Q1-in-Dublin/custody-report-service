import pytest
from sqlalchemy.orm import Session

from custody_report_service.repositories import jobs as jobs_repo

JOB = {
    "sha256": "a" * 64,
    "custodian": "Citi",
    "filename": "citi.csv",
    "storage_key": "uploads/" + "a" * 64 + ".csv",
}


@pytest.fixture
def session(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        yield s


def test_new_job_starts_pending(session):
    job_id = jobs_repo.insert_job(session, JOB)

    job = jobs_repo.get_job(session, job_id)

    assert job["status"] == "pending"
    assert job["started_at"] is None


def test_pending_job_can_be_claimed_once(session):
    job_id = jobs_repo.insert_job(session, JOB)

    assert jobs_repo.claim_job(session, job_id) is True
    assert jobs_repo.claim_job(session, job_id) is False
    assert jobs_repo.get_job(session, job_id)["status"] == "processing"


def test_done_job_cannot_go_back(session):
    job_id = jobs_repo.insert_job(session, JOB)
    jobs_repo.claim_job(session, job_id)
    jobs_repo.complete_job(session, job_id, document_id=None)

    assert jobs_repo.claim_job(session, job_id) is False
    assert jobs_repo.fail_job(session, job_id, "late failure") is False
    assert jobs_repo.get_job(session, job_id)["status"] == "done"


def test_pending_job_cannot_complete_without_claim(session):
    job_id = jobs_repo.insert_job(session, JOB)

    assert jobs_repo.complete_job(session, job_id, document_id=None) is False
    assert jobs_repo.get_job(session, job_id)["status"] == "pending"
