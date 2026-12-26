from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from redis import Redis
from sqlalchemy.orm import Session

from custody_report_service import cache
from custody_report_service.database import get_session
from custody_report_service.dependencies import require_scope
from custody_report_service.queue import get_fast_redis
from custody_report_service.schemas import HoldingOut, HoldingsPage
from custody_report_service.services import holdings as holdings_service

router = APIRouter(
    prefix="/holdings",
    tags=["holdings"],
    dependencies=[Depends(require_scope("holdings:read"))],
)


@router.get("")
def get_holdings(
    session: Annotated[Session, Depends(get_session)],
    redis: Annotated[Redis, Depends(get_fast_redis)],
    custodian_id: int | None = None,
    valuation_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HoldingsPage:
    key = None
    version = cache.get_version(redis)
    if version is not None:
        key = cache.page_key(version, custodian_id, valuation_date, limit, offset)
        cached = cache.read_cache(redis, key)
        if cached is not None:
            return HoldingsPage.model_validate_json(cached)

    items, total = holdings_service.get_holdings_page(
        session, custodian_id, valuation_date, limit, offset
    )
    page = HoldingsPage(items=items, total=total, limit=limit, offset=offset)
    if key is not None:
        cache.write_cache(redis, key, page.model_dump_json())
    return page


@router.get("/{custodian_id}/{isin}/{valuation_date}")
def get_holding(
    session: Annotated[Session, Depends(get_session)],
    custodian_id: int,
    isin: str,
    valuation_date: date,
) -> HoldingOut:
    return holdings_service.get_holding(session, custodian_id, isin, valuation_date)
