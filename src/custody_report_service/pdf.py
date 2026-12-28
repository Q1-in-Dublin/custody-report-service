from collections import defaultdict
from datetime import date
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from custody_report_service.models import Holding

TABLE_HEADER = ["ISIN", "Quantity", "Price", "Currency", "Value"]


def write_holdings_pdf(holdings: list[Holding], path: Path) -> None:
    """Write a holdings report PDF: one section per custodian with a table and total."""

    sections: defaultdict[tuple[str, date], list[Holding]] = defaultdict(list)
    for h in holdings:
        sections[(h.custodian, h.valuation_date)].append(h)

    styles = getSampleStyleSheet()
    story = [Paragraph("Custodian Holdings Report", styles["Title"])]

    for (custodian, valuation_date), items in sections.items():
        story.append(Paragraph(custodian, styles["Heading2"]))
        story.append(Paragraph(f"Valuation date: {valuation_date}", styles["Normal"]))
        rows = [TABLE_HEADER]
        for h in items:
            rows.append([h.isin, h.quantity, h.price, h.currency, h.value])

        story.append(Table(rows))
        total = sum(h.price * h.quantity for h in items)
        story.append(Paragraph(f"Total: {total:,.2f}", styles["Normal"]))
        story.append(Spacer(1, 12))

    SimpleDocTemplate(str(path), pagesize=A4).build(story)
