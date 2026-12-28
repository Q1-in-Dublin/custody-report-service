import re
from io import BytesIO

import pytest
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Table

from custody_report_service.errors import InvalidFileFormatError
from custody_report_service.pdf_text import extract_text


def test_empty_cell_stays_visible():
    buffer = BytesIO()
    rows = [
        ["ISIN", "Quantity", "Price", "Currency"],
        ["US0433218197", "433", "16.86", "USD"],
        ["GB8018451460", "162", "", "GBP"],
    ]
    SimpleDocTemplate(buffer).build([Table(rows)])

    text = extract_text(buffer.getvalue())

    assert re.search(r"433 {1,3}16\.86", text)
    assert re.search(r"162 {5,}GBP", text)


def test_not_a_pdf_raises():
    with pytest.raises(InvalidFileFormatError, match="not a readable PDF"):
        extract_text(b"isin,quantity\n")


def test_pdf_without_text_raises():
    buffer = BytesIO()
    page = canvas.Canvas(buffer)
    page.rect(100, 100, 50, 50)
    page.save()

    with pytest.raises(InvalidFileFormatError, match="PDF has no text"):
        extract_text(buffer.getvalue())
