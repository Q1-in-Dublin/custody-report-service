import io

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

from custody_report_service.errors import InvalidFileFormatError


def extract_text(data: bytes) -> str:
    """Return the text of a PDF with column positions, so empty cells stay visible."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            lines = []
            for number, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text(layout=True)
                if page.images and not page_text.strip():
                    raise InvalidFileFormatError(
                        f"Page {number} is an image without text"
                    )
                lines.extend(line.rstrip() for line in page_text.splitlines())
    except PdfminerException:
        raise InvalidFileFormatError("File is not a readable PDF") from None

    text = "\n".join(line for line in lines if line)
    if not text:
        raise InvalidFileFormatError(
            "PDF has no text (scanned images are not supported)"
        )
    return text
