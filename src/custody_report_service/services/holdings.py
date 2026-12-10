import csv
import hashlib
import io
import logging
from collections.abc import Iterable
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from custody_report_service import storage
from custody_report_service.errors import (
    DocumentConflictError,
    HoldingNotFoundError,
    InvalidFileFormatError,
    InvalidHoldingError,
    UnknownCustodianError,
)
from custody_report_service.formats import FORMATS
from custody_report_service.models import Holding
from custody_report_service.normalize import normalize
from custody_report_service.repositories import documents as documents_repo
from custody_report_service.repositories import holdings as holdings_repo

logger = logging.getLogger(__name__)


def get_holdings_page(
    session: Session,
    custodian_id: int | None,
    valuation_date: date | None,
    limit: int,
    offset: int,
) -> tuple[list[dict], int]:
    return holdings_repo.list_holdings(
        session, custodian_id, valuation_date, limit, offset
    )


def get_holding(
    session: Session, custodian_id: int, isin: str, valuation_date: date
) -> dict:
    holding = holdings_repo.get_holding(session, custodian_id, isin, valuation_date)

    if not holding:
        raise HoldingNotFoundError(
            f"No holding for custodian {custodian_id}, ISIN {isin} on {valuation_date}"
        )
    return holding


def load_holdings(session: Session, holdings: list[Holding]) -> int:
    count = _load_holdings(session, holdings)
    session.commit()
    return count


def _load_holdings(session: Session, holdings: list[Holding]) -> int:
    custodian_ids = holdings_repo.get_custodian_ids(session)
    rows = []
    for h in holdings:
        custodian_id = custodian_ids.get(h.custodian)
        if custodian_id is None:
            logger.warning("unknown custodian %r for %s, skipped", h.custodian, h.isin)
            continue
        rows.append(
            {
                "custodian_id": custodian_id,
                "isin": h.isin,
                "valuation_date": h.valuation_date,
                "quantity": h.quantity,
                "price": h.price,
                "currency": h.currency,
            }
        )
    holdings_repo.upsert_holdings(session, rows)
    return len(rows)


def parse_rows(rows: Iterable[dict]) -> tuple[list[Holding], list[dict]]:
    """Validate rows into holdings. Invalid rows are skipped with a reason."""
    holdings: list[Holding] = []
    skipped: list[dict] = []
    for line_no, row in enumerate(rows, start=2):
        try:
            holdings.append(Holding.from_row(row))
        except InvalidHoldingError as e:
            skipped.append({"line": line_no, "reason": str(e)})
    return holdings, skipped


def parse_holdings(text: str) -> tuple[list[Holding], list[dict]]:
    """Parse canonical CSV text into holdings"""
    return parse_rows(csv.DictReader(io.StringIO(text)))


def _result_from(doc: dict) -> dict:
    return {
        "document_id": doc["id"],
        "custodian": doc["custodian"],
        "rows_loaded": doc["rows_loaded"],
        "rows_skipped": doc["rows_skipped"],
        "skipped": doc["skipped"],
    }


def upload_holdings_csv(
    session: Session, custodian: str, filename: str, data: bytes
) -> tuple[dict, bool]:
    fmt = FORMATS.get(custodian)
    if fmt is None:
        raise UnknownCustodianError(
            f"Unknown custodian {custodian!r}. Supported: {sorted(FORMATS)}"
        )
    sha256 = hashlib.sha256(data).hexdigest()

    existing = documents_repo.get_by_sha256(session, sha256)
    if existing:
        return _existing_result(existing, custodian)

    key = f"uploads/{sha256}.csv"
    storage.put_object(key, data)

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidFileFormatError("file is not valid UTF-8") from None

    holdings, skipped = parse_rows(normalize(text, fmt))
    rows_loaded = _load_holdings(session, holdings)
    result = {
        "rows_loaded": rows_loaded,
        "rows_skipped": len(skipped),
        "skipped": skipped,
    }

    document_id = documents_repo.insert_document(
        session,
        {
            "sha256": sha256,
            "filename": filename,
            "storage_key": key,
            "size_bytes": len(data),
            "custodian": custodian,
            **result,
        },
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = documents_repo.get_by_sha256(session, sha256)
        return _existing_result(existing, custodian)
    return {"document_id": document_id, "custodian": custodian, **result}, True


def _existing_result(existing: dict, custodian: str) -> tuple[dict, bool]:
    if existing["custodian"] != custodian:
        raise DocumentConflictError(
            f"This file was already processed as {existing['custodian']!r}, "
            f"not {custodian!r}"
        )
    return _result_from(existing), False
