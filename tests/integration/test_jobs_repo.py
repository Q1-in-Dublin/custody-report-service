import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from custody_report_service.repositories import api_keys as api_keys_repo
from custody_report_service.repositories import deliveries as deliveries_repo
from custody_report_service.repositories import jobs as jobs_repo

JOB = {
    "sha256": "a" * 64,
    "custodian": "Citi",
    "filename": "citi.csv",
    "storage_key": "uploads/" + "a" * 64 + ".csv",
}

LEASE = 300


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

    assert jobs_repo.claim_job(session, job_id, LEASE) == 1
    assert jobs_repo.claim_job(session, job_id, LEASE) is None
    assert jobs_repo.get_job(session, job_id)["status"] == "processing"


def test_expired_lease_can_be_claimed_again(session):
    job_id = jobs_repo.insert_job(session, JOB)
    jobs_repo.claim_job(session, job_id, LEASE)

    assert jobs_repo.claim_job(session, job_id, LEASE) is None
    expire_lease(session, job_id)
    assert jobs_repo.claim_job(session, job_id, LEASE) == 2


def test_stale_worker_cannot_complete_after_reclaim(session):
    job_id = jobs_repo.insert_job(session, JOB)
    old_attempt = jobs_repo.claim_job(session, job_id, LEASE)
    expire_lease(session, job_id)
    new_attempt = jobs_repo.claim_job(session, job_id, LEASE)

    assert (
        jobs_repo.complete_job(session, job_id, old_attempt, document_id=None) is False
    )
    assert (
        jobs_repo.complete_job(session, job_id, new_attempt, document_id=None) is True
    )


def test_done_job_cannot_go_back(session):
    job_id = jobs_repo.insert_job(session, JOB)
    attempt = jobs_repo.claim_job(session, job_id, LEASE)
    jobs_repo.complete_job(session, job_id, attempt, document_id=None)

    assert jobs_repo.claim_job(session, job_id, LEASE) is None
    assert jobs_repo.fail_job(session, job_id, attempt, "late failure") is False
    assert jobs_repo.get_job(session, job_id)["status"] == "done"


def test_pending_job_cannot_complete_without_claim(session):
    job_id = jobs_repo.insert_job(session, JOB)

    assert jobs_repo.complete_job(session, job_id, 0, document_id=None) is False
    assert jobs_repo.get_job(session, job_id)["status"] == "pending"


def expire_lease(session, job_id):
    session.execute(
        text("""
            UPDATE jobs
            SET lease_expires_at = now() - interval '1 second'
            WHERE id = :id
        """),
        {"id": job_id},
    )


def new_job(session, char="b"):
    return jobs_repo.insert_job(
        session,
        {**JOB, "sha256": char * 64, "storage_key": f"uploads/{char * 64}.csv"},
    )


def make_due(session, job_id):
    session.execute(
        text("""
            UPDATE jobs
            SET run_after = now() - interval '1 second'
            WHERE id = :id
        """),
        {"id": job_id},
    )


def make_old(session, job_id):
    session.execute(
        text("""
            UPDATE jobs
            SET created_at = now() - interval '10 minutes'
            WHERE id = :id
        """),
        {"id": job_id},
    )


def make_enqueued_long_ago(session, job_id):
    session.execute(
        text("""
            UPDATE jobs
            SET enqueued_at = now() - interval '10 minutes'
            WHERE id = :id
        """),
        {"id": job_id},
    )


def test_retry_waits_until_run_after(session):
    job_id = jobs_repo.insert_job(session, JOB)
    attempt = jobs_repo.claim_job(session, job_id, LEASE)

    assert jobs_repo.retry_job(session, job_id, attempt, 60, "storage down") is True
    assert jobs_repo.get_job(session, job_id)["status"] == "pending"
    assert jobs_repo.claim_job(session, job_id, LEASE) is None
    make_due(session, job_id)
    assert jobs_repo.claim_job(session, job_id, LEASE) == 2


def test_stale_worker_cannot_schedule_a_retry(session):
    job_id = jobs_repo.insert_job(session, JOB)
    old_attempt = jobs_repo.claim_job(session, job_id, LEASE)
    expire_lease(session, job_id)
    jobs_repo.claim_job(session, job_id, LEASE)

    assert jobs_repo.retry_job(session, job_id, old_attempt, 60, "late") is False


def test_find_stuck_jobs(session):
    new_job(session, "b")  # just created, still in the queue
    lost = new_job(session, "c")
    make_old(session, lost)
    working = new_job(session, "d")
    jobs_repo.claim_job(session, working, LEASE)
    dead = new_job(session, "e")
    jobs_repo.claim_job(session, dead, LEASE)
    expire_lease(session, dead)

    stuck = jobs_repo.find_stuck_jobs(
        session, grace_seconds=60, requeue_seconds=120, limit=10
    )

    assert stuck == [lost, dead]


def test_sweep_does_not_requeue_a_job_it_just_enqueued(session):
    lost = new_job(session, "c")
    make_old(session, lost)

    first = jobs_repo.find_stuck_jobs(session, 60, 120, 10)
    assert first == [lost]

    second = jobs_repo.find_stuck_jobs(session, 60, 120, 10)
    assert second == []

    make_enqueued_long_ago(session, lost)
    third = jobs_repo.find_stuck_jobs(session, 60, 120, 10)
    assert third == [lost]


def test_claim_clears_enqueued_at(session):
    lost = new_job(session, "c")
    make_old(session, lost)
    jobs_repo.find_stuck_jobs(session, 60, 120, 10)

    jobs_repo.claim_job(session, lost, LEASE)
    enqueued_at = session.execute(
        text("SELECT enqueued_at FROM jobs WHERE id = :id"), {"id": lost}
    ).scalar_one()

    assert enqueued_at is None


def test_retry_clears_enqueued_at(session):
    lost = new_job(session, "c")
    attempt = jobs_repo.claim_job(session, lost, LEASE)
    session.execute(
        text("UPDATE jobs SET enqueued_at = now() WHERE id = :id"), {"id": lost}
    )
    jobs_repo.retry_job(session, lost, attempt, 30, "boom")
    enqueued_at = session.execute(
        text("SELECT enqueued_at FROM jobs WHERE id = :id"), {"id": lost}
    ).scalar_one()
    assert enqueued_at is None


def new_key(session, name, webhook_url=None, revoked=False):
    key_id = api_keys_repo.insert_api_key(
        session, name, f"{name:0<64}"[:64], ["documents:write"]
    )
    session.execute(
        text(
            "UPDATE api_keys SET webhook_url = :url, webhook_secret = :secret, "
            "revoked_at = CASE WHEN :revoked THEN now() END WHERE id = :id"
        ),
        {
            "url": webhook_url,
            "secret": "not-a-real-secret",
            "revoked": revoked,
            "id": key_id,
        },
    )
    return key_id


def test_record_deliveries_only_for_active_keys_with_a_url(session):
    job = new_job(session, "f")
    other_job = new_job(session, "g")

    hooked = new_key(session, "hooked", webhook_url="https://a.example/hook")
    plain = new_key(session, "plain")
    revoked = new_key(
        session, "revoked", webhook_url="https://r.example/hook", revoked=True
    )
    other = new_key(session, "other", webhook_url="https://o.example/hook")

    for key_id in (hooked, plain, revoked):
        jobs_repo.grant_access(session, job, key_id)

    jobs_repo.grant_access(session, other_job, other)

    deliveries_repo.record_deliveries(session, job, {"job_id": job})
    deliveries_repo.record_deliveries(session, job, {"job_id": job})

    rows = session.execute(text("SELECT api_key_id FROM webhook_deliveries")).all()

    assert [row.api_key_id for row in rows] == [hooked]
