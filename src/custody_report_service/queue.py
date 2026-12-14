from functools import lru_cache

from redis import Redis
from rq import Queue

from custody_report_service.config import get_settings

QUEUE_NAME = "uploads"


@lru_cache
def get_redis() -> Redis:
    url = get_settings().redis_url.get_secret_value()
    return Redis.from_url(url)


def get_queue() -> Queue:
    return Queue(QUEUE_NAME, connection=get_redis())
