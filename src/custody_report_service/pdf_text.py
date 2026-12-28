import io

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

from custody_report_service.errors import InvalidFileFormatError


def extract_text(data: bytes) -> str:
    """Return the text of a PDF with column positions, so empty cells stay visible."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            lines = [
                line.rstrip()
                for page in pdf.pages
                for line in page.extract_text(layout=True).splitlines()
            ]
    except PdfminerException:
        raise InvalidFileFormatError("File is not a readable PDF") from None

    text = "\n".join(line for line in lines if line)
    if not text:
        raise InvalidFileFormatError(
            "PDF has no text (scanned images are not supported)"
        )
    return text
