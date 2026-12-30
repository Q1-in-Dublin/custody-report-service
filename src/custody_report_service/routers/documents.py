from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from custody_report_service.database import get_session
from custody_report_service.dependencies import get_api_key, require_scope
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
    key: Annotated[dict, Depends(get_api_key)],
    file: UploadFile,
    response: Response,
    custodian: Annotated[
        str | None, Query(description="CSV layout, e.g. Citi. Leave out for a PDF.")
    ] = None,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> JobAccepted:
    if not (file.filename or "").lower().endswith((".csv", ".pdf")):
        raise UnsupportedFileError(
            f"Only .csv and .pdf files are accepted, got {file.filename!r}"
        )
    data = file.file.read()
    body, status_code = uploads_service.upload_with_idempotency(
        session, key["id"], custodian, file.filename, data, idempotency_key
    )

    response.headers["Location"] = f"/jobs/{body['job_id']}"
    response.status_code = status_code
    return body
