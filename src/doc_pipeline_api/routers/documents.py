from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy.orm import Session

from doc_pipeline_api.database import get_session
from doc_pipeline_api.errors import UnsupportedFileError
from doc_pipeline_api.schemas import UploadResult
from doc_pipeline_api.services import holdings as holdings_service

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
