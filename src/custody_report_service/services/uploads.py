import hashlib
import logging
import time

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from custody_report_service import storage
from custody_report_service.errors import (
    DocumentConflictError,
    InvalidFileFormatError,
    JobNotFoundError,
    UnknownCustodianError,
)
from custody_report_service.formats import FORMATS
from custody_report_service.normalize import normalize
from custody_report_service.queue import get_queue
from custody_report_service.repositories import documents as documents_repo
from custody_report_service.repositories import jobs as jobs_repo
from custody_report_service.services.holdings import parse_rows, upsert_holdings

logger = logging.getLogger(__name__)

LEASE_SECONDS = 300
MAX_ATTEMPTS = 5
RETRY_BASE_SECONDS = 30
STUCK_GRACE_SECONDS = 60
SWEEP_BATCH = 100


def accept_upload(
    session: Session, custodian: str, filename: str, data: bytes
) -> tuple[dict, bool]:

    fmt = FORMATS.get(custodian)
    if fmt is None:
        raise UnknownCustodianError(
            f"Unknown custodian {custodian!r}. Supported:{sorted(FORMATS)}"
        )

    sha256 = hashlib.sha256(data).hexdigest()
    existing = jobs_repo.get_job_by_sha256(session, sha256)

    if existing:
        return _existing_job(existing, custodian)
    key = f"uploads/{sha256}.csv"
    storage.put_object(key, data)

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidFileFormatError("File is not valid UTF-8") from None
    normalize(text, fmt)
    try:
        job_id = jobs_repo.insert_job(
            session,
            {
                "sha256": sha256,
                "custodian": custodian,
                "filename": filename,
                "storage_key": key,
            },
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = jobs_repo.get_job_by_sha256(session, sha256)
        return _existing_job(existing, custodian)

    get_queue().enqueue("custody_report_service.tasks.process_upload_job", job_id)
    return {"job_id": job_id, "status": "pending"}, True


def _existing_job(job: dict, custodian: str) -> tuple[dict, bool]:
    if job["custodian"] != custodian:
        raise DocumentConflictError(
            f"This file was already processed as {job['custodian']!r}, "
            f"not {custodian!r}"
        )
    return {"job_id": job["id"], "status": job["status"]}, False


def process_upload(session: Session, job_id: int) -> None:
    attempt = jobs_repo.claim_job(session, job_id, LEASE_SECONDS)
    if attempt is None:
        logger.info("job %s already claimed or finished, skipping", job_id)
        return
    session.commit()
    logger.info("job %s attempt %s claimed", job_id, attempt)

    started = time.perf_counter()
    job = jobs_repo.get_job(session, job_id)

    try:
        document_id = _load_job(session, job)
        if not jobs_repo.complete_job(session, job_id, attempt, document_id):
            session.rollback()
            logger.warning(
                "job %s attempt %s lost its lease after %.2fs, discarding results",
                job_id,
                attempt,
                time.perf_counter() - started,
            )
            return
        session.commit()
        logger.info(
            "job %s attempt %s done in %.2fs",
            job_id,
            attempt,
            time.perf_counter() - started,
        )
    except Exception as exc:
        session.rollback()
        logger.exception(
            "job %s attempt %s failed after %.2fs",
            job_id,
            attempt,
            time.perf_counter() - started,
        )
        _handle_failure(session, job_id, attempt, exc)


def _load_job(session: Session, job: dict) -> int:
    data = storage.get_object(job["storage_key"])
    fmt = FORMATS[job["custodian"]]
    holdings, skipped = parse_rows(normalize(data.decode("utf-8-sig"), fmt))
    rows_loaded = upsert_holdings(session, holdings)
    return documents_repo.insert_document(
        session,
        {
            "sha256": job["sha256"],
            "filename": job["filename"],
            "storage_key": job["storage_key"],
            "size_bytes": len(data),
            "custodian": job["custodian"],
            "rows_loaded": rows_loaded,
            "rows_skipped": len(skipped),
            "skipped": skipped,
        },
    )


def _retry_delay(attempt: int) -> int:
    return RETRY_BASE_SECONDS * 2 ** (attempt - 1)


def _public_error(exc: Exception) -> str:
    if isinstance(exc, InvalidFileFormatError):
        return str(exc)
    return "internal error"


def _handle_failure(
    session: Session, job_id: int, attempt: int, exc: Exception
) -> None:
    error = _public_error(exc)
    if isinstance(exc, InvalidFileFormatError) or attempt >= MAX_ATTEMPTS:
        jobs_repo.fail_job(session, job_id, attempt, error)
        logger.error("job %s attempt %s failed permanently: %s", job_id, attempt, error)

    else:
        delay = _retry_delay(attempt)
        jobs_repo.retry_job(session, job_id, attempt, delay, error)
        logger.warning(
            "job %s attempt %s will retry in %ss: %s", job_id, attempt, delay, error
        )
    session.commit()


def sweep_stuck_jobs(session: Session) -> int:
    job_ids = jobs_repo.find_stuck_jobs(session, STUCK_GRACE_SECONDS, SWEEP_BATCH)
    session.commit()
    queue = get_queue()
    for job_id in job_ids:
        queue.enqueue("custody_report_service.tasks.process_upload_job", job_id)

    if job_ids:
        logger.info("sweep re-enqueued %s jobs: %s", len(job_ids), job_ids)
    return len(job_ids)


def get_job(session: Session, job_id: int) -> dict:
    job = jobs_repo.get_job(session, job_id)
    if job is None:
        raise JobNotFoundError(f"job {job_id} not found")
    rows_loaded = job.pop("rows_loaded")
    rows_skipped = job.pop("rows_skipped")
    skipped = job.pop("skipped")

    if job["document_id"] is not None:
        job["result"] = {
            "rows_loaded": rows_loaded,
            "rows_skipped": rows_skipped,
            "skipped": skipped,
        }
    return job
