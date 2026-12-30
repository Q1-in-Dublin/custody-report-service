from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from custody_report_service.validation import matches


class ExtractedRow(BaseModel):
    isin: str | None
    quantity: str | None
    price: str | None
    currency: str | None
    value: str | None


class ExtractedSection(BaseModel):
    custodian: str | None
    valuation_date: str | None
    total: str | None
    rows: list[ExtractedRow]


class ExtractedReport(BaseModel):
    # Validation errors are logged, and must not carry the client's data.
    model_config = ConfigDict(hide_input_in_errors=True)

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
                "value": row.value,
            }


def total_matches(section: ExtractedSection) -> bool:
    """True if the printed values of the rows add up to the printed total."""
    if section.total is None:
        return False
    try:
        added = sum(Decimal(row.value) for row in section.rows)
    except (InvalidOperation, TypeError):
        return False
    return matches(added, section.total)
