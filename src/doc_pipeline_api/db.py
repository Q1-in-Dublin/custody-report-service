import logging
from decimal import Decimal

import psycopg

logger = logging.getLogger(__name__)


def load_fx_rates(url: str) -> dict[str, Decimal]:
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT currency, rate_to_eur FROM fx_rates")
            rows = cur.fetchall()
    return {currency: rate for currency, rate in rows}


if __name__ == "__main__":
    from sqlalchemy.orm import Session

    from doc_pipeline_api.database import get_engine
    from doc_pipeline_api.generator import generate_holdings
    from doc_pipeline_api.services import holdings as holdings_service

    logging.basicConfig(level="INFO")

    holdings = generate_holdings(rows=50, seed=42)
    with Session(get_engine()) as session:
        upserted = holdings_service.load_holdings(session, holdings)

    print(f"Upserted {upserted} of {len(holdings)}")
