import logging

logger = logging.getLogger(__name__)


def ping_job(message: str) -> str:
    logger.info("ping_job received %s", message)
    return f"pong: {message}"
