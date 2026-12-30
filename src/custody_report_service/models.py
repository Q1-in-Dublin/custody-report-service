from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from custody_report_service.errors import InvalidHoldingError
from custody_report_service.validation import (
    fits_database,
    is_valid_currency,
    is_valid_isin,
    matches,
)


@dataclass(frozen=True)
class Holding:
    custodian: str
    isin: str
    valuation_date: date
    quantity: Decimal
    price: Decimal
    currency: str

    @property
    def value(self) -> Decimal:
        return self.quantity * self.price

    @classmethod
    def from_row(cls, row: dict[str, str]) -> "Holding":
        """Build a Holding from a CSV row.
        Raises InvalidHoldingError on invalid or missing values.
        """
        isin = row.get("isin", "")
        if not is_valid_isin(isin):
            raise InvalidHoldingError(f"Invalid isin ={row['isin']!r}")
        try:
            quantity = Decimal(row["quantity"])
            price = Decimal(row["price"])
        except (ValueError, KeyError, InvalidOperation, TypeError) as e:
            raise InvalidHoldingError(
                f"invalid number: quantity={row.get('quantity')!r}, "
                f"price={row.get('price')!r}"
            ) from e

        try:
            valuation_date = date.fromisoformat(row["valuation_date"])
        except (ValueError, KeyError, TypeError) as e:
            raise InvalidHoldingError(
                f"invalid valuation_date: {row.get('valuation_date')!r}"
            ) from e

        if not quantity.is_finite() or not price.is_finite():
            raise InvalidHoldingError(
                f"non-finite number: quantity={row['quantity']!r}, "
                f"price={row['price']!r}"
            )

        if not fits_database(quantity) or not fits_database(price):
            raise InvalidHoldingError(
                f"number out of range: quantity={row['quantity']!r}, "
                f"price={row['price']!r}"
            )

        if price <= 0:
            raise InvalidHoldingError(f"non-positive price: {row['price']!r}")
        # Only PDF rows carry the printed value.
        value = row.get("value")
        if value is not None and not matches(quantity * price, value):
            raise InvalidHoldingError(
                f"quantity x price is {quantity * price}, but the report says {value}"
            )
        currency = row.get("currency")
        if not is_valid_currency(currency):
            raise InvalidHoldingError(f"invalid currency: {currency!r}")

        return cls(
            custodian=row["custodian"],
            isin=row["isin"],
            valuation_date=valuation_date,
            quantity=quantity,
            price=price,
            currency=row["currency"],
        )
