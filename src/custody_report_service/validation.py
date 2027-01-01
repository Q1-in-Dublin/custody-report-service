import re
from decimal import Decimal

ISIN_PATTERN = re.compile(r"[A-Z]{2}[A-Z0-9]{9}[0-9]")


def is_valid_isin(isin: str) -> bool:
    if not isinstance(isin, str):
        return False
    if not ISIN_PATTERN.fullmatch(isin):
        return False

    digits = "".join(str(int(c, 36)) for c in isin)
    total = 0

    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n = n * 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


CURRENCY_PATTERN = re.compile(r"[A-Z]{3}")


def is_valid_currency(currency: str | None) -> bool:
    return bool(currency and CURRENCY_PATTERN.fullmatch(currency))


def fits_database(number: Decimal) -> bool:
    """True if NUMERIC(20, 6) can store the number without changing it."""
    try:
        return abs(number) < 10**14 and round(number, 6) == number
    except ArithmeticError:
        return False


def matches(calculated: Decimal, printed: str) -> bool:
    """True if a printed amount agrees with a calculated one, to the cent."""
    try:
        return abs(calculated - Decimal(printed)) <= Decimal("0.01")
    except ArithmeticError:
        return False


def make_isin(base11: str) -> str:
    for d in "0123456789":
        candidate = base11 + d
        if is_valid_isin(candidate):
            return candidate
    raise ValueError(f"no check digit found for {base11!r}")
