from typing import Protocol

from pydantic import BaseModel


class ExtractedRow(BaseModel):
    isin: str | None
    quantity: str | None
    price: str | None
    currency: str | None


class ExtractedSection(BaseModel):
    custodian: str | None
    valuation_date: str | None
    total: str | None
    rows: list[ExtractedRow]


class ExtractedReport(BaseModel):
    sections: list[ExtractedSection]


class Extractor(Protocol):
    """Anything that can turn report text into an ExtractedReport."""

    def extract(self, text: str) -> ExtractedReport: ...
