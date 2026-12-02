from decimal import Decimal

import psycopg


def load_fx_rates(url: str) -> dict[str, Decimal]:
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT currency, rate_to_eur FROM fx_rates")
            rows = cur.fetchall()
    return {currency: rate for currency, rate in rows}


if __name__ == "__main__":
    from doc_pipeline_api.config import get_settings

    print(load_fx_rates(get_settings().database_url))
