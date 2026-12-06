from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, Query
from sqlalchemy.orm import Session

from doc_pipeline_api.database import get_session
from doc_pipeline_api.db import list_holdings
from doc_pipeline_api.schemas import HoldingsPage

app = FastAPI(title="doc-pipeline-api")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/holdings")
def get_holdings(
    session: Annotated[Session, Depends(get_session)],
    custodian_id: int | None = None,
    valuation_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HoldingsPage:
    items, total = list_holdings(session, custodian_id, valuation_date, limit, offset)
    return HoldingsPage(items=items, total=total, limit=limit, offset=offset)