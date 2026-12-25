import logging
from datetime import date

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

TTL_SECONDS = 300
VERSION_KEY = "holdings:version"


def bump_version(redis: Redis) -> None:
    try:
        redis.incr(VERSION_KEY)
    except RedisError:
        logger.warning("cache version bump failed")


def page_key(
    version: int,
    custodian_id: int | None,
    valuation_date: date | None,
    limit: int,
    offset: int,
) -> str:
    return f"holdings:v{version}:{custodian_id}:{valuation_date}:{limit}:{offset}"


def read_cache(redis: Redis, key: str) -> bytes | None:
    try:
        return redis.get(key)
    except RedisError:
        logger.warning("cache read failed")
        return None


def write_cache(redis: Redis, key: str, value: str) -> None:
    try:
        redis.set(key, value, ex=TTL_SECONDS)
    except RedisError:
        logger.warning("cache write failed")


def get_version(redis: Redis) -> int | None:
    try:
        value = redis.get(VERSION_KEY)
    except RedisError:
        logger.warning("cache version read failed")
        return None
    return int(value) if value is not None else 0
