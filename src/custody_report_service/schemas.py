from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from custody_report_service.extraction import ExtractedRow


class HoldingOut(BaseModel):
    custodian: str
    custodian_id: int
    isin: str
    valuation_date: date
    quantity: Decimal
    price: Decimal
    currency: str


class HoldingsPage(BaseModel):
    items: list[HoldingOut]
    total: int
    limit: int
    offset: int


class SkippedRow(BaseModel):
    line: int
    reason: str


class UploadResult(BaseModel):
    document_id: int
    custodian: str | None
    rows_loaded: int
    rows_skipped: int
    skipped: list[SkippedRow]


class JobAccepted(BaseModel):
    job_id: int
    status: str


class JobResult(BaseModel):
    rows_loaded: int
    rows_skipped: int
    reviews_pending: int
    skipped: list[SkippedRow]


class JobOut(BaseModel):
    id: int
    status: str
    custodian: str | None
    filename: str
    document_id: int | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    result: JobResult | None = None


class ReviewItemOut(BaseModel):
    id: int
    job_id: int
    custodian: str | None
    valuation_date: str | None
    reason: str
    rows: list[dict]
    created_at: datetime


class CorrectedSection(BaseModel):
    """What the report really says, as read by a person."""

    custodian: str
    valuation_date: str
    rows: list[ExtractedRow] = Field(min_length=1)


class ReviewApproved(BaseModel):
    rows_loaded: int
