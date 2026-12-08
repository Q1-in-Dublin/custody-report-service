from datetime import date

from sqlalchemy.orm import Session

from doc_pipeline_api.errors import HoldingNotFoundError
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
