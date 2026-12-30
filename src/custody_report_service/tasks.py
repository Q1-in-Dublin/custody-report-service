import logging

from sqlalchemy.orm import Session

from custody_report_service.database import get_engine
from custody_report_service.llm import GeminiExtractor
from custody_report_service.services import uploads as uploads_service

logger = logging.getLogger(__name__)


def ping_job(message: str) -> str:
    logger.info("ping_job received %s", message)
    return f"pong: {message}"


def process_upload_job(job_id: int) -> None:
    with Session(get_engine()) as session:
        uploads_service.process_upload(session, job_id, GeminiExtractor())
