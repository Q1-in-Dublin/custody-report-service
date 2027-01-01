from custody_report_service.extraction import (
    ExtractedReport,
    ExtractedSection,
    to_rows,
    total_matches,
)
from custody_report_service.models import Holding
from custody_report_service.services.holdings import parse_rows


def split_report(
    report: ExtractedReport, currencies: set[str], custodians: set[str]
) -> tuple[list[Holding], list[dict]]:
    """Split a report into holdings to load and items for a person to review."""
    holdings: list[Holding] = []
    items: list[dict] = []
    for section in report.sections:
        rows = list(to_rows(section))
        if not total_matches(section):
            reason = "rows do not add up to the printed total"
            items.append(_item(section, reason, rows))
            continue
        for row in rows:
            good, bad = parse_rows([row], currencies, custodians)
            holdings.extend(good)
            items.extend(_item(section, b["reason"], [row]) for b in bad)
    return holdings, items


def _item(section: ExtractedSection, reason: str, rows: list[dict]) -> dict:
    return {
        "custodian": section.custodian,
        "valuation_date": section.valuation_date,
        "reason": reason,
        "rows": rows,
    }
