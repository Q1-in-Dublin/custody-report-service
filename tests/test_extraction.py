from custody_report_service.extraction import (
    ExtractedReport,
    ExtractedRow,
    ExtractedSection,
    to_rows,
)
from custody_report_service.services.holdings import parse_rows


def make_report(*rows):
    section = ExtractedSection(
        custodian="BNY", valuation_date="2026-11-30", total=None, rows=list(rows)
    )
    return ExtractedReport(sections=[section])


def test_bad_rows_are_skipped_and_good_rows_are_kept():
    good = ExtractedRow(
        isin="US0433218197", quantity="433", price="16.86", currency="USD"
    )
    no_price = good.model_copy(update={"price": None})
    no_currency = good.model_copy(update={"currency": None})

    holdings, skipped = parse_rows(to_rows(make_report(good, no_price, no_currency)))

    assert len(holdings) == 1
    assert holdings[0].custodian == "BNY"
    assert len(skipped) == 2
    assert "price=None" in skipped[0]["reason"]
    assert "invalid currency" in skipped[1]["reason"]
