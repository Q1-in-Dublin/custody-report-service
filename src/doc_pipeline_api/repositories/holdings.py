from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

WHERE_HOLDINGS = """
    WHERE (CAST(:custodian_id AS int) IS NULL OR h.custodian_id = :custodian_id)
      AND (CAST(:valuation_date AS date) IS NULL OR h.valuation_date = :valuation_date)
"""

LIST_HOLDINGS = f"""
    SELECT c.name AS custodian, h.custodian_id, h.isin, h.valuation_date,
           h.quantity, h.price, h.currency
    FROM holdings h
    JOIN custodians c ON c.id = h.custodian_id
    {WHERE_HOLDINGS}
    ORDER BY c.name, h.isin, h.valuation_date
    LIMIT :limit OFFSET :offset
"""

COUNT_HOLDINGS = f"""
    SELECT COUNT(*) FROM holdings h
    {WHERE_HOLDINGS}
"""

GET_HOLDING = """
    SELECT c.name AS custodian, h.custodian_id, h.isin, h.valuation_date,
           h.quantity, h.price, h.currency
    FROM holdings h
    JOIN custodians c ON c.id = h.custodian_id
    WHERE h.custodian_id = :custodian_id
      AND h.isin = :isin
      AND h.valuation_date = :valuation_date
"""


def list_holdings(
    session: Session,
    custodian_id: int | None = None,
    valuation_date: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict], int]:
    params = {"custodian_id": custodian_id, "valuation_date": valuation_date}
    total = session.execute(text(COUNT_HOLDINGS), params).scalar_one()
    result = session.execute(
        text(LIST_HOLDINGS),
        {**params, "limit": limit, "offset": offset},
    )
    return [dict(row) for row in result.mappings()], total


def get_holding(
    session: Session, custodian_id: int, isin: str, valuation_date: date
) -> dict | None:
    row = (
        session.execute(
            text(GET_HOLDING),
            {
                "custodian_id": custodian_id,
                "isin": isin,
                "valuation_date": valuation_date,
            },
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None
