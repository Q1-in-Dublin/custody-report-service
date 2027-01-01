import csv
import io
import logging
from collections.abc import Iterable
from datetime import date

from sqlalchemy.orm import Session

from custody_report_service.errors import (
    HoldingNotFoundError,
    InvalidHoldingError,
)
from custody_report_service.models import Holding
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
    count = upsert_holdings(session, holdings)
    session.commit()
    return count


def upsert_holdings(session: Session, holdings: list[Holding]) -> int:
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


def known_names(session: Session) -> tuple[set[str], set[str]]:
    """Currencies and custodians the database can store."""
    currencies = holdings_repo.get_currencies(session)
    return currencies, set(holdings_repo.get_custodian_ids(session))


def parse_rows(
    rows: Iterable[dict],
    currencies: set[str] | None = None,
    custodians: set[str] | None = None,
    first_line: int = 2,
) -> tuple[list[Holding], list[dict]]:
    """Validate rows into holdings. Invalid rows are skipped with a reason.

    Rows outside the given currencies or custodians are skipped too.
    """
    holdings: list[Holding] = []
    skipped: list[dict] = []
    for line_no, row in enumerate(rows, start=first_line):
        try:
            holding = Holding.from_row(row)
            if currencies is not None and holding.currency not in currencies:
                raise InvalidHoldingError(f"unknown currency: {holding.currency!r}")
            if custodians is not None and holding.custodian not in custodians:
                raise InvalidHoldingError(f"unknown custodian: {holding.custodian!r}")
            holdings.append(holding)
        except InvalidHoldingError as e:
            skipped.append({"line": line_no, "reason": str(e)})
    return holdings, skipped


def parse_holdings(text: str) -> tuple[list[Holding], list[dict]]:
    """Parse canonical CSV text into holdings"""
    return parse_rows(csv.DictReader(io.StringIO(text)))
