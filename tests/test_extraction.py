import pytest

from custody_report_service.extraction import (
    ExtractedReport,
    ExtractedRow,
    ExtractedSection,
    to_rows,
    total_matches,
)
from custody_report_service.services.holdings import parse_rows


def make_report(*rows):
    section = ExtractedSection(
        custodian="BNY", valuation_date="2026-11-30", total=None, rows=list(rows)
    )
    return ExtractedReport(sections=[section])


def test_bad_rows_are_skipped_and_good_rows_are_kept():
    good = ExtractedRow(
        isin="US0433218197",
        quantity="433",
        price="16.86",
        currency="USD",
        value="7300.38",
    )
    no_price = good.model_copy(update={"price": None})
    no_currency = good.model_copy(update={"currency": None})

    holdings, skipped = parse_rows(to_rows(make_report(good, no_price, no_currency)))

    assert len(holdings) == 1
    assert holdings[0].custodian == "BNY"
    assert len(skipped) == 2
    assert "price=None" in skipped[0]["reason"]
    assert "invalid currency" in skipped[1]["reason"]


def test_a_misread_price_is_skipped():
    good = ExtractedRow(
        isin="US0433218197",
        quantity="433",
        price="16.86",
        currency="USD",
        value="7300.38",
    )
    misread = good.model_copy(update={"price": "18.66"})

    holdings, skipped = parse_rows(to_rows(make_report(good, misread)))

    assert len(holdings) == 1
    assert "but the report says 7300.38" in skipped[0]["reason"]


def make_section(total, *values):
    rows = [
        ExtractedRow(isin="X", quantity="1", price="1", currency="USD", value=value)
        for value in values
    ]
    return ExtractedSection(
        custodian="BNY", valuation_date="2026-11-30", total=total, rows=rows
    )


def test_total_matches_when_every_row_is_there():
    assert total_matches(make_section("44140.80", "7300.38", "36840.42"))


@pytest.mark.parametrize(
    "section",
    [
        make_section("44140.80", "36840.42"),  # a row is missing
        make_section(None, "7300.38"),
        make_section("7300.38", None),
        make_section("abc", "7300.38"),
    ],
)
def test_total_does_not_match(section):
    assert not total_matches(section)
