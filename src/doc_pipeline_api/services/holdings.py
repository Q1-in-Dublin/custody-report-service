import logging
from datetime import date

from sqlalchemy.orm import Session

from doc_pipeline_api.errors import HoldingNotFoundError
from doc_pipeline_api.models import Holding
from doc_pipeline_api.repositories import holdings as holdings_repo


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
