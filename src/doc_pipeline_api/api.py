from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI

from doc_pipeline_api.config import Settings, get_settings
from doc_pipeline_api.db import list_holdings
from doc_pipeline_api.schemas import HoldingOut

app = FastAPI(title="doc-pipeline-api")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/holdings")
def get_holdings(
    settings: Annotated[Settings, Depends(get_settings)],
    custodian_id: int | None = None,
    valuation_date: date | None = None,
) -> list[HoldingOut]:
    return list_holdings(settings.database_url, custodian_id, valuation_date)
