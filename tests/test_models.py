import dataclasses
from datetime import date
from decimal import Decimal, InvalidOperation

import pytest

from custody_report_service.errors import InvalidHoldingError
from custody_report_service.models import Holding


def make_row(**overrides: str) -> dict[str, str]:
    row = {
        "custodian": "Pershing",
        "isin": "US0378331005",
        "valuation_date": "2026-11-30",
        "quantity": "100",
        "price": "189.50",
        "currency": "USD",
    }
    unknown = set(overrides) - set(row)
    assert not unknown, f"unknown columns: {unknown}"
    row.update(overrides)
    return row


def test_value_is_quantity_times_price():
    h = Holding.from_row(make_row())
    assert h.value == Decimal("18950.00")


def test_holding_is_frozen():
    h = Holding.from_row(make_row())
    with pytest.raises(dataclasses.FrozenInstanceError):
        h.price = 200.0


def test_invalid_quantity_raises():
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(make_row(quantity="abc"))


def test_empty_price_raises():
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(make_row(price=""))


def test_error_keeps_original_cause():
    with pytest.raises(InvalidHoldingError) as exc_info:
        Holding.from_row(make_row(quantity="abc"))
    assert isinstance(exc_info.value.__cause__, InvalidOperation)


def test_error_message_includes_bad_value():
    with pytest.raises(InvalidHoldingError, match="quantity='abc'"):
        Holding.from_row(make_row(quantity="abc"))


def test_quantity_with_spaces_is_parsed():
    h = Holding.from_row(make_row(quantity=" 100 "))
    assert h.quantity == 100


def test_quantity_with_thousands_separator_raises():
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(make_row(quantity="100,000"))


@pytest.mark.parametrize("bad", ["nan", "inf"])
def test_nan_quantity_raises(bad):
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(make_row(quantity=bad))


def test_negative_quantity_is_accepted():
    h = Holding.from_row(make_row(quantity="-50"))
    assert h.quantity == -50


def test_missing_column_raises_invalid_holding():
    row = make_row()
    del row["price"]
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(row)


# @pytest.mark.xfail(reason="TODO: from_row should validate ISIN with is_valid_isin")
def test_invalid_isin_raises():
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(make_row(isin="NOT_AN_ISIN"))


def test_from_row_parses_valid_row():
    h = Holding.from_row(make_row())
    assert h.custodian == "Pershing"
    assert h.valuation_date == date(2026, 11, 30)
    assert h.quantity == Decimal("100")
    assert h.price == Decimal("189.50")


@pytest.mark.parametrize("bad", ["30/11/2026", "", "2026-13-01"])
def test_invalid_valuation_date_raises(bad):
    with pytest.raises(InvalidHoldingError, match="valuation_date"):
        Holding.from_row(make_row(valuation_date=bad))


def test_invalid_price_raises():
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(make_row(price="abc"))


@pytest.mark.parametrize("bad", ["0", "-5", "-0.01"])
def test_non_positive_price_raises(bad):
    with pytest.raises(InvalidHoldingError, match="non-positive price"):
        Holding.from_row(make_row(price=bad))


@pytest.mark.parametrize("column", ["quantity", "price", "valuation_date", "isin"])
def test_missing_trailing_value_raises(column):
    row = make_row()
    row[column] = None
    with pytest.raises(InvalidHoldingError):
        Holding.from_row(row)


@pytest.mark.parametrize("bad", [None, "", "usd", "US", "USDX"])
def test_invalid_currency_raises(bad):
    with pytest.raises(InvalidHoldingError, match="invalid currency"):
        Holding.from_row(make_row(currency=bad))


@pytest.mark.parametrize("bad", ["0.0000001", "1.23456789", "100000000000000"])
def test_number_the_database_would_change_or_reject_raises(bad):
    with pytest.raises(InvalidHoldingError, match="number out of range"):
        Holding.from_row(make_row(price=bad))


def test_trailing_zeros_are_accepted():
    assert Holding.from_row(make_row(price="1.50000000")).price == Decimal("1.5")
