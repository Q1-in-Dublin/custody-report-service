from datetime import date
from decimal import Decimal

from pydantic import BaseModel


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
    rows_loaded: int
    rows_skipped: int
    skipped: list[SkippedRow]
