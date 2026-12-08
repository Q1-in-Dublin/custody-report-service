from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from doc_pipeline_api.database import get_session
from doc_pipeline_api.schemas import HoldingOut, HoldingsPage
from doc_pipeline_api.services import holdings as holdings_service

router = APIRouter(prefix="/holdings", tags=["holdings"])


@router.get("")
def get_holdings(
    session: Annotated[Session, Depends(get_session)],
    custodian_id: int | None = None,
    valuation_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HoldingsPage:
    items, total = holdings_service.get_holdings_page(
        session, custodian_id, valuation_date, limit, offset
    )
    return HoldingsPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{custodian_id}/{isin}/{valuation_date}")
def get_holding(
    session: Annotated[Session, Depends(get_session)],
    custodian_id: int,
    isin: str,
    valuation_date: date,
) -> HoldingOut:
    return holdings_service.get_holding(session, custodian_id, isin, valuation_date)
