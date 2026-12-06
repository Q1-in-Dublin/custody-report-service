from datetime import date

from fastapi import FastAPI

from doc_pipeline_api.config import get_settings
from doc_pipeline_api.db import list_holdings
from doc_pipeline_api.schemas import HoldingOut

app = FastAPI(title="doc-pipeline-api")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/holdings")
def get_holdings(
    custodian_id: int | None = None, valuation_date: date | None = None
) -> list[HoldingOut]:
    return list_holdings(get_settings().database_url, custodian_id, valuation_date)
