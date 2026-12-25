import logging
from decimal import Decimal

import psycopg

from custody_report_service import cache
from custody_report_service.queue import get_redis

logger = logging.getLogger(__name__)


def load_fx_rates(url: str) -> dict[str, Decimal]:
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT currency, rate_to_eur FROM fx_rates")
            rows = cur.fetchall()
    return {currency: rate for currency, rate in rows}


if __name__ == "__main__":
    from sqlalchemy.orm import Session

    from custody_report_service.database import get_engine
    from custody_report_service.generator import generate_holdings
    from custody_report_service.services import holdings as holdings_service

    logging.basicConfig(level="INFO")

    holdings = generate_holdings(rows=50, seed=42)
    with Session(get_engine()) as session:
        upserted = holdings_service.load_holdings(session, holdings)
    cache.bump_version(get_redis())
    print(f"Upserted {upserted} of {len(holdings)}")
