from dataclasses import replace
from datetime import date
from decimal import Decimal

from pypdf import PdfReader

from custody_report_service.models import Holding
from custody_report_service.pdf import write_holdings_pdf

VALUATION_DATE = date(2026, 11, 30)


def make_holdings() -> list[Holding]:
    return [
        Holding(
            custodian="Pershing",
            isin="US0378331005",
            valuation_date=VALUATION_DATE,
            quantity=Decimal("100"),
            price=Decimal("189.5"),
            currency="USD",
        ),
        Holding(
            custodian="Pershing",
            isin="US5949181045",
            valuation_date=VALUATION_DATE,
            quantity=Decimal("40"),
            price=Decimal("415.2"),
            currency="USD",
        ),
        Holding(
            custodian="Citi",
            isin="IE00B4L5Y983",
            valuation_date=VALUATION_DATE,
            quantity=Decimal("10"),
            price=Decimal("100"),
            currency="EUR",
        ),
    ]


def test_pdf_has_title(tmp_path):
    path = tmp_path / "report.pdf"
    write_holdings_pdf(make_holdings(), path)

    reader = PdfReader(path)
    text = "".join(page.extract_text() for page in reader.pages)
    assert "Custodian Holdings Report" in text


def test_pdf_has_each_custodian(tmp_path):
    path = tmp_path / "report.pdf"
    write_holdings_pdf(make_holdings(), path)

    reader = PdfReader(path)
    text = "".join(page.extract_text() for page in reader.pages)
    assert "Pershing" in text
    assert "Citi" in text


def test_pdf_has_total_per_custodian(tmp_path):
    path = tmp_path / "report.pdf"
    write_holdings_pdf(make_holdings(), path)

    reader = PdfReader(path)
    text = "".join(page.extract_text() for page in reader.pages)
    assert "Total: 35,558.00" in text
    assert "Total: 1,000.00" in text


def test_pdf_has_valuation_date(tmp_path):
    path = tmp_path / "report.pdf"
    write_holdings_pdf(make_holdings(), path)

    reader = PdfReader(path)
    text = "".join(page.extract_text() for page in reader.pages)
    assert "Valuation date: 2026-11-30" in text


def test_pdf_splits_sections_by_date(tmp_path):
    path = tmp_path / "report.pdf"
    older = replace(make_holdings()[0], valuation_date=date(2026, 10, 31))
    write_holdings_pdf([older, *make_holdings()], path)

    reader = PdfReader(path)
    text = "".join(page.extract_text() for page in reader.pages)
    assert "Valuation date: 2026-10-31" in text
    assert "Valuation date: 2026-11-30" in text
