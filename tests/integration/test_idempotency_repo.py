import hashlib
import json

import pytest
from sqlalchemy.orm import Session

from custody_report_service.repositories import api_keys as api_keys_repo
from custody_report_service.repositories import idempotency as idempotency_repo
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


def new_api_key(session, name):
    key_hash = hashlib.sha256(name.encode()).hexdigest()
    return api_keys_repo.insert_api_key(session, name, key_hash, ["documents:write"])


def test_first_claim_wins(session):
    alice = new_api_key(session, "alice")

    assert idempotency_repo.claim_key(session, alice, "k1", "h" * 64) is True
    assert idempotency_repo.claim_key(session, alice, "k1", "h" * 64) is False


def test_same_key_is_separate_per_api_key(session):
    alice = new_api_key(session, "alice")
    bob = new_api_key(session, "bob")

    assert idempotency_repo.claim_key(session, alice, "k1", "h" * 64) is True
    assert idempotency_repo.claim_key(session, bob, "k1", "h" * 64) is True


def test_saved_response_is_read_back(session):
    alice = new_api_key(session, "alice")
    idempotency_repo.claim_key(session, alice, "k1", "h" * 64)

    pending = idempotency_repo.get_key(session, alice, "k1")
    assert pending["response_status"] is None

    idempotency_repo.save_response(
        session,
        alice,
        "k1",
        "h" * 64,
        202,
        json.dumps({"job_id": 7, "status": "pending"}),
    )
    saved = idempotency_repo.get_key(session, alice, "k1")
    assert saved["response_status"] == 202
    assert saved["response_body"] == {"job_id": 7, "status": "pending"}


def test_access_is_granted_per_api_key(session):
    alice = new_api_key(session, "alice")
    bob = new_api_key(session, "bob")
    job_id = jobs_repo.insert_job(session, JOB)

    assert jobs_repo.has_access(session, job_id, alice) is False

    jobs_repo.grant_access(session, job_id, alice)
    jobs_repo.grant_access(session, job_id, alice)

    assert jobs_repo.has_access(session, job_id, alice) is True
    assert jobs_repo.has_access(session, job_id, bob) is False


def test_save_response_does_not_overwrite_another_request(session):
    alice = new_api_key(session, "alice")
    idempotency_repo.claim_key(session, alice, "k1", "g" * 64)
    idempotency_repo.save_response(
        session, alice, "k1", "g" * 64, 202, json.dumps({"job_id": 2})
    )

    idempotency_repo.save_response(
        session, alice, "k1", "f" * 64, 202, json.dumps({"job_id": 1})
    )

    saved = idempotency_repo.get_key(session, alice, "k1")
    assert saved["response_body"] == {"job_id": 2}
