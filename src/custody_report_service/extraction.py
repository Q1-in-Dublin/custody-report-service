from collections.abc import Iterator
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


def to_rows(report: ExtractedReport) -> Iterator[dict]:
    """Flatten a report into rows that Holding.from_row can check."""
    for section in report.sections:
        for row in section.rows:
            yield {
                "custodian": section.custodian,
                "valuation_date": section.valuation_date,
                "isin": row.isin,
                "quantity": row.quantity,
                "price": row.price,
                "currency": row.currency,
            }
