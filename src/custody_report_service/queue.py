from functools import lru_cache

from redis import Redis
from rq import Queue

from custody_report_service.config import get_settings

QUEUE_NAME = "uploads"
REDIS_TIMEOUT_SECONDS = 0.2
REDIS_CONNECT_TIMEOUT_SECONDS = 0.2


@lru_cache
def get_redis() -> Redis:
    url = get_settings().redis_url.get_secret_value()
    return Redis.from_url(url)


@lru_cache
def get_fast_redis() -> Redis:
    """For optional work on the request path: give up quickly and carry on."""
    url = get_settings().redis_url.get_secret_value()
    return Redis.from_url(
        url,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
        socket_connect_timeout=REDIS_CONNECT_TIMEOUT_SECONDS,
    )


def get_queue() -> Queue:
    return Queue(QUEUE_NAME, connection=get_redis())
