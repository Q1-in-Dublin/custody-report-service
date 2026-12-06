import logging
from datetime import date
from decimal import Decimal

import psycopg
from sqlalchemy import text
from sqlalchemy.orm import Session

from doc_pipeline_api.models import Holding

logger = logging.getLogger(__name__)

UPSERT_HOLDING = """
    INSERT INTO holdings
        (custodian_id, isin, valuation_date, quantity, price, currency)
    VALUES (%s, %s, %s, %s, %s, %s)
    ON CONFLICT (custodian_id, isin, valuation_date)
    DO UPDATE SET
        quantity = EXCLUDED.quantity,
        price    = EXCLUDED.price,
        currency = EXCLUDED.currency
"""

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


def load_holdings(url: str, holdings: list[Holding]) -> int:
    """Upsert holdings in one transaction. Unknown custodians are skipped.
    Returns the number of rows inserted or updated."""
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT name, id FROM custodians")
            custodian_ids = dict(cur.fetchall())

            rows = []
            for h in holdings:
                custodian_id = custodian_ids.get(h.custodian)
                if custodian_id is None:
                    logger.warning(
                        "unknown custodian %r, skipped %s", h.custodian, h.isin
                    )
                    continue
                rows.append(
                    (
                        custodian_id,
                        h.isin,
                        h.valuation_date,
                        h.quantity,
                        h.price,
                        h.currency,
                    )
                )

            cur.executemany(UPSERT_HOLDING, rows)
    return len(rows)


def load_fx_rates(url: str) -> dict[str, Decimal]:
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT currency, rate_to_eur FROM fx_rates")
            rows = cur.fetchall()
    return {currency: rate for currency, rate in rows}


if __name__ == "__main__":
    from doc_pipeline_api.config import get_settings
    from doc_pipeline_api.generator import generate_holdings

    logging.basicConfig(level="INFO")
    url = get_settings().database_url

    holdings = generate_holdings(rows=50, seed=42)
    upserted = load_holdings(url, holdings)

    print(f"Upserted {upserted} of {len(holdings)}")
