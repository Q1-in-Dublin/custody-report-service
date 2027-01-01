from custody_report_service.extraction import (
    ExtractedReport,
    ExtractedRow,
    ExtractedSection,
)
from custody_report_service.services.reviews import split_report

GOOD = ExtractedRow(
    isin="US0433218197", quantity="433", price="16.86", currency="USD", value="7300.38"
)
MISREAD = GOOD.model_copy(update={"price": "18.66"})


def split(total, *rows):
    section = ExtractedSection(
        custodian="BNY", valuation_date="2026-11-30", total=total, rows=list(rows)
    )
    return split_report(ExtractedReport(sections=[section]), {"USD"}, {"BNY"})


def test_only_the_misread_row_is_held():
    holdings, items = split("14600.76", GOOD, MISREAD)

    assert len(holdings) == 1
    assert len(items) == 1
    assert items[0]["rows"][0]["price"] == "18.66"


def test_the_whole_section_is_held_when_a_row_is_missing():
    holdings, items = split("14600.76", GOOD)

    assert holdings == []
    assert len(items[0]["rows"]) == 1
    assert "do not add up" in items[0]["reason"]
