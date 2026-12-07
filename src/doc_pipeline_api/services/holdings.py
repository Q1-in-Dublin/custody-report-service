from datetime import date

from sqlalchemy.orm import Session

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
