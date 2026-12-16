from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from custody_report_service.database import get_session
from custody_report_service.dependencies import require_scope
from custody_report_service.schemas import JobOut
from custody_report_service.services import uploads as uploads_service

router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
    dependencies=[Depends(require_scope("documents:write"))],
)


@router.get("/{job_id}")
def get_job(
    session: Annotated[Session, Depends(get_session)],
    job_id: int,
) -> JobOut:
    return uploads_service.get_job(session, job_id)
