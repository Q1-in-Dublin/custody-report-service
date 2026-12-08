import csv
import io
import logging
from datetime import date

from sqlalchemy.orm import Session

from custody_report_service import storage
from custody_report_service.errors import HoldingNotFoundError, InvalidHoldingError
from custody_report_service.models import Holding
from custody_report_service.repositories import holdings as holdings_repo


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
    """Upsert holdings in one transaction. Unknown custodians are skipped.
    Returns the number of rows inserted or updated."""
    custodian_ids = holdings_repo.get_custodian_ids(session)

    rows = []
    for h in holdings:
        custodian_id = custodian_ids.get(h.custodian)
        if custodian_ids is None:
            logging.warning("unknown custodian %r, skipped %s", h.custodian, h.isin)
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
    session.commit()
    return len(rows)


def parse_holdings(text: str) -> tuple[list[Holding], list[dict]]:
    """Parse CSV text into holdings. Invalid rows are skipped with a reason."""
    holdings: list[Holding] = []
    skipped: list[dict] = []
    reader = csv.DictReader(io.StringIO(text))
    for line_no, row in enumerate(reader, start=2):
        try:
            holdings.append(Holding.from_row(row))
        except InvalidHoldingError as e:
            skipped.append({"line": line_no, "reason": str(e)})
    return holdings, skipped


def upload_holdings_csv(session: Session, filename: str, data: bytes) -> dict:
    key = f"uploads/{date.today().isoformat()}/{filename}"
    storage.put_object(key, data)

    text = data.decode("utf-8")
    holdings, skipped = parse_holdings(text)
    rows_loaded = load_holdings(session, holdings)
    return {
        "rows_loaded": rows_loaded,
        "rows_skipped": len(skipped),
        "skipped": skipped,
    }
