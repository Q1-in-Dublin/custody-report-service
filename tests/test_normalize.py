import csv
import io
from datetime import date
from decimal import Decimal

import pytest

from custody_report_service.formats import FORMATS
from custody_report_service.models import Holding
from custody_report_service.normalize import denormalize, normalize


def _to_csv(rows: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


@pytest.mark.parametrize("custodian", list(FORMATS.keys()))
def test_round_trip(custodian):
    fmt = FORMATS[custodian]
    original = Holding(
        custodian=custodian,
        isin="US0378331005",
        valuation_date=date(2026, 11, 30),
        quantity=Decimal("1500.00"),
        price=Decimal("101.25"),
        currency="USD",
    )
    text = _to_csv([denormalize(original, fmt)])
    rows = normalize(text, fmt)
    restored = Holding.from_row(rows[0])

    assert restored == original
