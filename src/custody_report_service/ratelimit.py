import logging

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)
TOKEN_BUCKET_SCRIPT = """
local capacity = tonumber(ARGV[1])
local refill = tonumber(ARGV[2])
local time = redis.call('TIME')
local now = tonumber(time[1]) + tonumber(time[2]) / 1000000

local data = redis.call('HMGET', KEYS[1], 'tokens', 'updated')
local tokens = tonumber(data[1]) or capacity
local updated = tonumber(data[2]) or now

tokens = math.min(capacity, tokens + (now - updated) * refill)

local allowed = 0
local retry_after = 0
if tokens >= 1 then
  tokens = tokens - 1
  allowed = 1
else
  retry_after = math.ceil((1 - tokens) / refill)
end

redis.call('HSET', KEYS[1], 'tokens', tokens, 'updated', now)
redis.call('EXPIRE', KEYS[1], math.ceil(capacity / refill))
return {allowed, retry_after}
"""


def take_token(
    redis: Redis, key: str, capacity: int, refill: float
) -> tuple[bool, int]:
    try:
        allowed, retry_after = redis.eval(TOKEN_BUCKET_SCRIPT, 1, key, capacity, refill)
    except RedisError:
        logger.warning("rate limit check failed", exc_info=True)
        return True, 0
    return bool(allowed), retry_after
