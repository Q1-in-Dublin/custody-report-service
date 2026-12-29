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
    ORDER BY h.custodian_id, h.isin, h.valuation_date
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

UPSERT_HOLDING = """
    INSERT INTO holdings
        (custodian_id, isin, valuation_date, quantity, price, currency)
    VALUES (:custodian_id, :isin, :valuation_date, :quantity, :price, :currency)
    ON CONFLICT (custodian_id, isin, valuation_date)
    DO UPDATE SET
        quantity = EXCLUDED.quantity,
        price    = EXCLUDED.price,
        currency = EXCLUDED.currency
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


def get_custodian_ids(session: Session) -> dict[str, int]:
    rows = session.execute(text("SELECT name, id FROM custodians")).all()
    return {name: id_ for name, id_ in rows}


def get_currencies(session: Session) -> set[str]:
    return set(session.execute(text("SELECT currency FROM fx_rates")).scalars())


def upsert_holdings(session: Session, rows: list[dict]) -> None:
    if rows:
        session.execute(text(UPSERT_HOLDING), rows)
