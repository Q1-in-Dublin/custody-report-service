import os
import time
import uuid

import pytest
from redis import Redis

from custody_report_service.ratelimit import take_token

TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL")


@pytest.fixture
def real_redis():
    if not TEST_REDIS_URL:
        pytest.skip("TEST_REDIS_URL is not set")
    return Redis.from_url(TEST_REDIS_URL)


@pytest.fixture
def bucket(real_redis):
    key = f"ratelimit:test:{uuid.uuid4()}"
    yield key
    real_redis.delete(key)


def test_blocks_when_bucket_is_empty(real_redis, bucket):
    assert take_token(real_redis, bucket, 2, 1) == (True, 0)
    assert take_token(real_redis, bucket, 2, 1) == (True, 0)
    assert take_token(real_redis, bucket, 2, 1) == (False, 1)


def test_refills_over_time(real_redis, bucket):
    assert take_token(real_redis, bucket, 1, 10)[0] is True
    assert take_token(real_redis, bucket, 1, 10)[0] is False
    time.sleep(0.2)
    assert take_token(real_redis, bucket, 1, 10)[0] is True
