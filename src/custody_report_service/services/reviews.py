from sqlalchemy.orm import Session

from custody_report_service import cache
from custody_report_service.errors import InvalidReviewError, ReviewItemNotFoundError
from custody_report_service.extraction import (
    ExtractedReport,
    ExtractedSection,
    to_rows,
    total_matches,
)
from custody_report_service.models import Holding
from custody_report_service.queue import get_redis
from custody_report_service.repositories import reviews as reviews_repo
from custody_report_service.schemas import CorrectedSection
from custody_report_service.services.holdings import (
    known_names,
    parse_rows,
    upsert_holdings,
)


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


def list_pending(session: Session, api_key_id: int, limit: int) -> list[dict]:
    return reviews_repo.list_pending(session, api_key_id, limit)


def reject(session: Session, item_id: int, api_key_id: int) -> None:
    _resolve(session, item_id, api_key_id, "rejected")
    session.commit()


def approve(
    session: Session, item_id: int, api_key_id: int, section: CorrectedSection
) -> int:
    """Load the rows a person corrected. They pass the same checks as any other."""
    _resolve(session, item_id, api_key_id, "approved")
    holdings, bad = parse_rows(to_rows(section), *known_names(session), first_line=1)
    if bad:
        reasons = "; ".join(f"row {b['line']}: {b['reason']}" for b in bad)
        raise InvalidReviewError(reasons)
    loaded = upsert_holdings(session, holdings)
    session.commit()
    cache.bump_version(get_redis())
    return loaded


def _resolve(session: Session, item_id: int, api_key_id: int, status: str) -> None:
    if not reviews_repo.resolve_item(session, item_id, api_key_id, status):
        raise ReviewItemNotFoundError(f"review item {item_id} not found")
