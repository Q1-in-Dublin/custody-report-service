from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from redis import Redis
from sqlalchemy.orm import Session

from custody_report_service.database import get_session
from custody_report_service.dependencies import get_api_key, require_scope
from custody_report_service.queue import get_fast_redis
from custody_report_service.schemas import (
    CorrectedSection,
    ReviewApproved,
    ReviewItemOut,
)
from custody_report_service.services import reviews as reviews_service

router = APIRouter(
    prefix="/reviews",
    tags=["reviews"],
    dependencies=[Depends(require_scope("documents:write"))],
)


@router.get("")
def list_reviews(
    session: Annotated[Session, Depends(get_session)],
    key: Annotated[dict, Depends(get_api_key)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ReviewItemOut]:
    """Items waiting for a person, oldest first."""
    return reviews_service.list_pending(session, key["id"], limit)


@router.post("/{item_id}/approve")
def approve_review(
    item_id: int,
    section: CorrectedSection,
    session: Annotated[Session, Depends(get_session)],
    redis: Annotated[Redis, Depends(get_fast_redis)],
    key: Annotated[dict, Depends(get_api_key)],
) -> ReviewApproved:
    loaded = reviews_service.approve(session, redis, item_id, key["id"], section)
    return ReviewApproved(rows_loaded=loaded)


@router.post("/{item_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject_review(
    item_id: int,
    session: Annotated[Session, Depends(get_session)],
    key: Annotated[dict, Depends(get_api_key)],
) -> None:
    reviews_service.reject(session, item_id, key["id"])
