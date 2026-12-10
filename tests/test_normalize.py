import csv
import io
from datetime import date
from decimal import Decimal

import pytest

from custody_report_service.errors import InvalidFileFormatError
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


def test_normalize_empty_file_raises():
    with pytest.raises(InvalidFileFormatError, match="empty"):
        normalize("", FORMATS["Citi"])


def test_normailze_wrong_columns_raises():
    bny_text = "isin_code,as_of,shares,px,ccy\nX,20261130,1,1,USD\n"
    with pytest.raises(InvalidFileFormatError, match="missing columns"):
        normalize(bny_text, FORMATS["Citi"])
