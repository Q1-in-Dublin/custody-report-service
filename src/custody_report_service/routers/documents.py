from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy.orm import Session

from custody_report_service.database import get_session
from custody_report_service.errors import UnsupportedFileError
from custody_report_service.schemas import UploadResult
from custody_report_service.services import holdings as holdings_service

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("")
def upload_docuemnt(
    session: Annotated[Session, Depends(get_session)],
    file: UploadFile,
) -> UploadResult:
    if not (file.filename or "").lower().endswith("csv"):
        raise UnsupportedFileError(
            f"Only .csv files are accepted, got {file.filename!r}"
        )
    text = file.file.read().decode("utf-8")
    return holdings_service.upload_holdings_csv(session, text)
