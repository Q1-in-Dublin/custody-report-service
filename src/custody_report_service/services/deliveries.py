import logging

from sqlalchemy.orm import Session

from custody_report_service import webhooks
from custody_report_service.repositories import deliveries as deliveries_repo

logger = logging.getLogger(__name__)

LEASE_SECONDS = 60
MAX_ATTEMPTS = 5
RETRY_BASE_SECONDS = 30
BATCH_SIZE = 10


def deliver_due(session: Session) -> int:
    # Claim one row right before sending it, so the revocation check is fresh
    # and a lease never waits behind other sends.
    handled = 0
    for _ in range(BATCH_SIZE):
        claimed = deliveries_repo.claim_deliveries(session, LEASE_SECONDS, 1)
        session.commit()
        if not claimed:
            break
        _deliver_one(session, claimed[0])
        handled += 1
    return handled


def _deliver_one(session: Session, delivery: dict) -> None:
    delivery_id = delivery["id"]
    attempts = delivery["attempts"]

    if delivery["revoked_at"] is not None or delivery["webhook_url"] is None:
        deliveries_repo.mark_failed(
            session, delivery_id, attempts, "key revoked or webhook removed"
        )
    elif _send(delivery):
        deliveries_repo.mark_delivered(session, delivery_id, attempts)
    elif attempts >= MAX_ATTEMPTS:
        deliveries_repo.mark_failed(session, delivery_id, attempts, "delivery failed")
    else:
        delay = RETRY_BASE_SECONDS * 2 ** (attempts - 1)
        deliveries_repo.mark_retry(
            session, delivery_id, attempts, delay, "delivery failed"
        )
    session.commit()


def _send(delivery: dict) -> bool:
    try:
        return webhooks.send_webhook(
            delivery["webhook_url"], delivery["webhook_secret"], delivery["payload"]
        )
    except Exception as exc:
        logger.error("delivery %s raised %s", delivery["id"], type(exc).__name__)
        return False
