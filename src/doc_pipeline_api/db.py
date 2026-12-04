import logging
from decimal import Decimal

import psycopg

from doc_pipeline_api.models import Holding

logger = logging.getLogger(__name__)

INSERT_HOLDING = """
    INSERT INTO holdings (custodian, custodian_id, isin, quantity, price, currency)
    VALUES (%s, %s, %s, %s, %s, %s)
"""
UPSERT_HOLDING = """
    INSERT INTO holdings
        (custodian, custodian_id, isin, valuation_date, quantity, price, currency)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (custodian_id, isin, valuation_date)
    DO UPDATE SET
        quantity = EXCLUDED.quantity,
        price    = EXCLUDED.price,
        currency = EXCLUDED.currency
"""


def load_holdings(url: str, holdings: list[Holding]) -> int:
    """Insert holdings in one transaction. Unknown custodians are skipped.
    Returns the number of rows inserted."""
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
                        h.custodian,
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

    print(f"Inserted {upserted} of {len(holdings)}")
