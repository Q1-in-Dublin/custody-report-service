from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from custody_report_service.database import get_session
from custody_report_service.dependencies import require_scope
from custody_report_service.errors import UnsupportedFileError
from custody_report_service.schemas import JobAccepted
from custody_report_service.services import uploads as uploads_service

router = APIRouter(
    prefix="/documents",
    tags=["documents"],
    dependencies=[Depends(require_scope("documents:write"))],
)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def upload_document(
    session: Annotated[Session, Depends(get_session)],
    file: UploadFile,
    response: Response,
    custodian: Annotated[str, Query(description="custodian format, e.g. Citi")],
) -> JobAccepted:
    if not (file.filename or "").lower().endswith(".csv"):
        raise UnsupportedFileError(
            f"Only .csv files are accepted, got {file.filename!r}"
        )
    data = file.file.read()
    result, created = uploads_service.accept_upload(
        session, custodian, file.filename, data
    )

    response.headers["Location"] = f"/jobs/{result['job_id']}"
    if result["status"] in ("done", "failed"):
        response.status_code = status.HTTP_200_OK
    return result
