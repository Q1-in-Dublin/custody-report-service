from sqlalchemy import text
from sqlalchemy.orm import Session

INSERT_JOB = text("""
    INSERT INTO jobs (sha256, custodian, filename, storage_key)
    VALUES (:sha256, :custodian, :filename, :storage_key)
    RETURNING id
""")

GET_JOB = text("""
    SELECT j.id, j.sha256, j.custodian, j.filename, j.storage_key, j.status,
    j.document_id, j.error, j.created_at, j.started_at, j.finished_at,
    d.rows_loaded, d.rows_skipped, d.skipped
    FROM jobs AS j
    LEFT JOIN documents d ON d.id = j.document_id
    WHERE j.id = :id
""")

COMPLETE_JOB = text("""
    UPDATE jobs
    SET status = 'done', document_id = :document_id, finished_at = now(),
        lease_expires_at = NULL
    WHERE id = :id AND status = 'processing' AND attempts = :attempt
""")

FAIL_JOB = text("""
    UPDATE jobs
    SET status = 'failed', error = :error, finished_at = now(),
        lease_expires_at = NULL
    WHERE id = :id AND status = 'processing' AND attempts = :attempt
""")

GET_JOB_BY_SHA256 = text("""
    SELECT id, sha256, custodian, filename, storage_key, status,
           document_id, error, created_at, started_at, finished_at
    FROM jobs
    WHERE sha256 = :sha256
""")

CLAIM_JOB = text("""
    UPDATE jobs
    SET status = 'processing',
        started_at = now(),
        attempts = attempts + 1,
        lease_expires_at = now() + make_interval(secs => :lease_seconds),
        run_after = NULL,
        enqueued_at = NULL
    WHERE id = :id
      AND (
            (status = 'pending' AND (run_after IS NULL OR run_after <= now()))
         OR (status = 'processing' AND lease_expires_at < now())
      )
    RETURNING attempts
""")

FIND_STUCK_JOBS = text("""
    UPDATE jobs
    SET enqueued_at = now()
    WHERE id IN (
        SELECT id FROM jobs
        WHERE ((status = 'pending' AND run_after IS NULL
                AND created_at < now() - make_interval(secs => :grace_seconds))
            OR (status = 'pending' AND run_after <= now())
            OR (status = 'processing' AND lease_expires_at < now()))
          AND (enqueued_at IS NULL
               OR enqueued_at < now() - make_interval(secs => :requeue_seconds))
        ORDER BY id
        LIMIT :limit
        FOR UPDATE SKIP LOCKED
    )
    RETURNING id
""")

RETRY_JOB = text("""
    UPDATE jobs
    SET status = 'pending',
        error = :error,
        lease_expires_at = NULL,
        run_after = now() + make_interval(secs => :delay_seconds),
        enqueued_at = NULL
      
    WHERE id = :id AND status = 'processing' AND attempts = :attempt
""")

GRANT_ACCESS = text("""
    INSERT INTO job_access (job_id, api_key_id)
    VALUES (:job_id, :api_key_id)
    ON CONFLICT DO NOTHING
""")

HAS_ACCESS = text("""
    SELECT 1 FROM job_access
    WHERE job_id = :job_id AND api_key_id = :api_key_id
""")

FIND_WEBHOOK_TARGETS = text("""
    SELECT k.id, k.webhook_url, k.webhook_secret
    FROM job_access a
    JOIN api_keys k ON k.id = a.api_key_id
    WHERE a.job_id = :job_id
      AND k.webhook_url IS NOT NULL
      AND k.revoked_at IS NULL
    ORDER BY k.id
""")


def insert_job(session: Session, job: dict) -> int:
    return session.execute(INSERT_JOB, job).one().id


def get_job(session: Session, job_id: int) -> dict | None:
    row = session.execute(GET_JOB, {"id": job_id}).mappings().first()
    return dict(row) if row else None


def claim_job(session: Session, job_id: int, lease_seconds: int) -> int | None:
    row = session.execute(
        CLAIM_JOB, {"id": job_id, "lease_seconds": lease_seconds}
    ).first()
    return row[0] if row else None


def complete_job(
    session: Session,
    job_id: int,
    attempt: int,
    document_id: int,
) -> bool:
    result = session.execute(
        COMPLETE_JOB, {"id": job_id, "attempt": attempt, "document_id": document_id}
    )
    return result.rowcount == 1


def fail_job(session: Session, job_id: int, attempt: int, error: str) -> bool:
    result = session.execute(
        FAIL_JOB, {"id": job_id, "attempt": attempt, "error": error}
    )
    return result.rowcount == 1


def get_job_by_sha256(session: Session, sha256: str) -> dict | None:
    row = session.execute(GET_JOB_BY_SHA256, {"sha256": sha256}).mappings().first()
    return dict(row) if row else None


def find_stuck_jobs(
    session: Session, grace_seconds: int, requeue_seconds: int, limit: int
) -> list[int]:
    rows = session.execute(
        FIND_STUCK_JOBS,
        {
            "grace_seconds": grace_seconds,
            "requeue_seconds": requeue_seconds,
            "limit": limit,
        },
    )
    return sorted(row.id for row in rows)


def retry_job(
    session: Session, job_id: int, attempt: int, delay_seconds: int, error: str
) -> bool:
    result = session.execute(
        RETRY_JOB,
        {
            "id": job_id,
            "attempt": attempt,
            "delay_seconds": delay_seconds,
            "error": error,
        },
    )
    return result.rowcount == 1


def grant_access(session: Session, job_id: int, api_key_id: int) -> None:
    session.execute(GRANT_ACCESS, {"job_id": job_id, "api_key_id": api_key_id})


def has_access(session: Session, job_id: int, api_key_id: int) -> bool:
    row = session.execute(
        HAS_ACCESS, {"job_id": job_id, "api_key_id": api_key_id}
    ).first()
    return row is not None


def find_webhook_targets(session: Session, job_id: int) -> list[dict]:
    rows = session.execute(FIND_WEBHOOK_TARGETS, {"job_id": job_id}).mappings()
    return [dict(row) for row in rows]
