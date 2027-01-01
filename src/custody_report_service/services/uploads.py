import hashlib
import json
import logging
import time

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from custody_report_service import cache, storage
from custody_report_service.errors import (
    DocumentConflictError,
    IdempotencyKeyInUseError,
    IdempotencyKeyMismatchError,
    InvalidFileFormatError,
    JobNotFoundError,
    UnknownCustodianError,
)
from custody_report_service.extraction import Extractor
from custody_report_service.formats import FORMATS
from custody_report_service.normalize import normalize
from custody_report_service.pdf_text import extract_text
from custody_report_service.queue import get_queue, get_redis
from custody_report_service.repositories import deliveries as deliveries_repo
from custody_report_service.repositories import documents as documents_repo
from custody_report_service.repositories import holdings as holdings_repo
from custody_report_service.repositories import idempotency as idempotency_repo
from custody_report_service.repositories import jobs as jobs_repo
from custody_report_service.repositories import reviews as reviews_repo
from custody_report_service.services.holdings import parse_rows, upsert_holdings
from custody_report_service.services.reviews import split_report

logger = logging.getLogger(__name__)

LEASE_SECONDS = 300
MAX_ATTEMPTS = 5
RETRY_BASE_SECONDS = 30
STUCK_GRACE_SECONDS = 60
REQUEUE_AFTER_SECONDS = 120
SWEEP_BATCH = 100


def accept_upload(
    session: Session,
    api_key_id: int,
    custodian: str | None,
    filename: str,
    data: bytes,
) -> tuple[dict, bool]:
    is_pdf = filename.lower().endswith(".pdf")
    if is_pdf and custodian is not None:
        raise UnknownCustodianError("A PDF names its own custodians, so leave it out")
    if not is_pdf and custodian not in FORMATS:
        raise UnknownCustodianError(
            f"Unknown custodian {custodian!r}. Supported:{sorted(FORMATS)}"
        )

    sha256 = hashlib.sha256(data).hexdigest()
    existing = jobs_repo.get_job_by_sha256(session, sha256)

    if existing:
        return _existing_job(session, existing, custodian, api_key_id)
    key = f"uploads/{sha256}{'.pdf' if is_pdf else '.csv'}"
    storage.put_object(key, data)

    if is_pdf:
        extract_text(data)
    else:
        _check_csv(data, custodian)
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
        jobs_repo.grant_access(session, job_id, api_key_id)
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = jobs_repo.get_job_by_sha256(session, sha256)
        return _existing_job(session, existing, custodian, api_key_id)

    get_queue().enqueue("custody_report_service.tasks.process_upload_job", job_id)
    return {"job_id": job_id, "status": "pending"}, True


def _check_csv(data: bytes, custodian: str) -> None:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidFileFormatError("File is not valid UTF-8") from None
    normalize(text, FORMATS[custodian])


def _existing_job(
    session: Session, job: dict, custodian: str | None, api_key_id: int
) -> tuple[dict, bool]:
    if job["custodian"] != custodian:
        raise DocumentConflictError(
            f"This file was already processed as {job['custodian']!r}, "
            f"not {custodian!r}"
        )
    jobs_repo.grant_access(session, job["id"], api_key_id)
    session.commit()
    return {"job_id": job["id"], "status": job["status"]}, False


def process_upload(session: Session, job_id: int, extractor: Extractor) -> None:
    attempt = jobs_repo.claim_job(session, job_id, LEASE_SECONDS)
    if attempt is None:
        logger.info("job %s already claimed or finished, skipping", job_id)
        return
    session.commit()
    logger.info("job %s attempt %s claimed", job_id, attempt)

    started = time.perf_counter()
    job = jobs_repo.get_job(session, job_id)
    # Give the connection back: reading a PDF can wait up to two minutes on the LLM.
    session.commit()

    try:
        document_id = _load_job(session, job, extractor)
        if not jobs_repo.complete_job(session, job_id, attempt, document_id):
            session.rollback()
            logger.warning(
                "job %s attempt %s lost its lease after %.2fs, discarding results",
                job_id,
                attempt,
                time.perf_counter() - started,
            )
            return
        payload = {"job_id": job_id, "status": "done", "error": None}
        deliveries_repo.record_deliveries(session, job_id, payload)
        session.commit()
        cache.bump_version(get_redis())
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


def _load_job(session: Session, job: dict, extractor: Extractor) -> int:
    data = storage.get_object(job["storage_key"])
    skipped: list[dict] = []
    items: list[dict] = []
    if job["storage_key"].endswith(".pdf"):
        report = extractor.extract(extract_text(data))
        holdings, items = split_report(report, *_known_names(session))
    else:
        rows = normalize(data.decode("utf-8-sig"), FORMATS[job["custodian"]])
        holdings, skipped = parse_rows(rows, *_known_names(session))

    reviews_repo.insert_items(session, job["id"], items)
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
            "rows_skipped": len(skipped) + sum(len(item["rows"]) for item in items),
            "skipped": skipped,
        },
    )


def _known_names(session: Session) -> tuple[set[str], set[str]]:
    """Currencies and custodians the database can store."""
    currencies = holdings_repo.get_currencies(session)
    return currencies, set(holdings_repo.get_custodian_ids(session))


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
    finished = isinstance(exc, InvalidFileFormatError) or attempt >= MAX_ATTEMPTS
    notify = False
    if finished:
        notify = jobs_repo.fail_job(session, job_id, attempt, error)
        if notify:
            payload = {"job_id": job_id, "status": "failed", "error": error}
            deliveries_repo.record_deliveries(session, job_id, payload)
        logger.error("job %s attempt %s failed permanently: %s", job_id, attempt, error)
    else:
        delay = _retry_delay(attempt)
        jobs_repo.retry_job(session, job_id, attempt, delay, error)
        logger.warning(
            "job %s attempt %s will retry in %ss: %s", job_id, attempt, delay, error
        )
    session.commit()


def sweep_stuck_jobs(session: Session) -> int:
    job_ids = jobs_repo.find_stuck_jobs(
        session, STUCK_GRACE_SECONDS, REQUEUE_AFTER_SECONDS, SWEEP_BATCH
    )
    session.commit()
    queue = get_queue()
    for job_id in job_ids:
        queue.enqueue("custody_report_service.tasks.process_upload_job", job_id)

    if job_ids:
        logger.info("sweep re-enqueued %s jobs: %s", len(job_ids), job_ids)
    return len(job_ids)


def get_job(session: Session, job_id: int, api_key_id: int) -> dict:
    job = jobs_repo.get_job(session, job_id)
    if job is None or not jobs_repo.has_access(session, job_id, api_key_id):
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


def upload_with_idempotency(
    session: Session,
    api_key_id: int,
    custodian: str | None,
    filename: str,
    data: bytes,
    idempotency_key: str | None,
) -> tuple[dict, int]:
    if idempotency_key is None:
        body, _ = accept_upload(session, api_key_id, custodian, filename, data)
        return body, _status_code(body)
    file_hash = hashlib.sha256(data).hexdigest()
    request_hash = hashlib.sha256(f"{custodian}:{file_hash}".encode()).hexdigest()
    claimed = idempotency_repo.claim_key(
        session, api_key_id, idempotency_key, request_hash
    )
    if not claimed:
        saved = idempotency_repo.get_key(session, api_key_id, idempotency_key)
        if saved["request_hash"] != request_hash:
            raise IdempotencyKeyMismatchError(
                "This Idempotency-Key was already used for a different request"
            )
        if saved["response_status"] is None:
            raise IdempotencyKeyInUseError(
                "A request with this Idempotency-Key is still in progress"
            )
        return saved["response_body"], saved["response_status"]

    body, _ = accept_upload(session, api_key_id, custodian, filename, data)
    status = _status_code(body)
    idempotency_repo.save_response(
        session, api_key_id, idempotency_key, request_hash, status, json.dumps(body)
    )
    session.commit()
    return body, status


def _status_code(body: dict) -> int:
    return 200 if body["status"] in ("done", "failed") else 202
