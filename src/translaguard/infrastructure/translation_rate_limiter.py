"""Redis token-bucket limits for requests and provider attempts."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from translaguard.domain.translation import (
    RateLimitInfo,
    TranslationInfrastructureUnavailable,
    TranslationRateLimited,
)

logger = structlog.get_logger(__name__)

_LIMIT_KEY_PREFIX = "translation:limit:v1:"
_OPERATION_TIMEOUT_SECONDS = 3.0
_TOKEN_BUCKETS_SCRIPT = """
local count = #KEYS
local clock = redis.call('TIME')
local now = tonumber(clock[1]) + tonumber(clock[2]) / 1000000
local tokens_by_key = {}
local capacities = {}
local refills = {}
local ttls = {}
local allowed = 1
local denied_index = 0
local retry_after = 0

for i = 1, count do
  local capacity = tonumber(ARGV[(i - 1) * 4 + 1])
  local refill_per_second = tonumber(ARGV[(i - 1) * 4 + 2])
  local cost = tonumber(ARGV[(i - 1) * 4 + 3])
  local ttl = tonumber(ARGV[(i - 1) * 4 + 4])
  capacities[i] = capacity
  refills[i] = refill_per_second
  ttls[i] = ttl

  local current = redis.call('HMGET', KEYS[i], 'tokens', 'ts')
  local tokens = tonumber(current[1])
  local last_refill = tonumber(current[2])
  if tokens == nil then
    tokens = capacity
    last_refill = now
  end
  local elapsed = math.max(0, now - last_refill)
  tokens = math.min(capacity, tokens + elapsed * refill_per_second)
  tokens_by_key[i] = tokens

  if tokens < cost and allowed == 1 then
    allowed = 0
    denied_index = i
    retry_after = math.ceil((cost - tokens) / refill_per_second)
  end
end

if allowed == 1 then
  for i = 1, count do
    local cost = tonumber(ARGV[(i - 1) * 4 + 3])
    local remaining_tokens = tokens_by_key[i] - cost
    redis.call(
      'HSET',
      KEYS[i],
      'tokens',
      tostring(remaining_tokens),
      'ts',
      tostring(now)
    )
    redis.call('EXPIRE', KEYS[i], ttls[i])
  end
  local first_cost = tonumber(ARGV[3])
  local first_remaining = tokens_by_key[1] - first_cost
  local reset_after = math.ceil(
    math.max(0, capacities[1] - first_remaining) / refills[1]
  )
  return {1, 0, math.floor(first_remaining), reset_after, 0, capacities[1]}
end

local remaining = math.floor(tokens_by_key[denied_index])
local reset_after = math.ceil(
  math.max(0, capacities[denied_index] - tokens_by_key[denied_index])
  / refills[denied_index]
)
return {
  0,
  denied_index,
  remaining,
  reset_after,
  retry_after,
  capacities[denied_index]
}
"""


@dataclass(frozen=True, slots=True)
class _LimitSpec:
    key: str
    capacity: int
    refill_per_second: float

    @property
    def ttl_seconds(self) -> int:
        return max(60, int((self.capacity / self.refill_per_second) * 2) + 1)


@dataclass(frozen=True, slots=True)
class _ConsumeResult:
    allowed: bool
    limit: int
    remaining: int
    reset_after_seconds: int
    retry_after_seconds: int


class RedisTranslationRateLimiter:
    """Apply user-request and provider-attempt token buckets."""

    def __init__(
        self,
        redis: Redis,
        *,
        user_requests_per_minute: int,
        user_provider_attempts_per_day: int,
        global_provider_attempts_per_minute: int,
        global_provider_attempts_per_day: int,
    ) -> None:
        for value in (
            user_requests_per_minute,
            user_provider_attempts_per_day,
            global_provider_attempts_per_minute,
            global_provider_attempts_per_day,
        ):
            if value < 1:
                raise ValueError("rate-limit capacities must be positive")
        self._redis = redis
        self._user_requests_per_minute = user_requests_per_minute
        self._user_provider_attempts_per_day = user_provider_attempts_per_day
        self._global_provider_attempts_per_minute = (
            global_provider_attempts_per_minute
        )
        self._global_provider_attempts_per_day = global_provider_attempts_per_day

    async def consume_user_request(self, *, user_id: UUID) -> RateLimitInfo:
        spec = _LimitSpec(
            key=(f"{_LIMIT_KEY_PREFIX}user:{user_id}:requests:minute"),
            capacity=self._user_requests_per_minute,
            refill_per_second=self._user_requests_per_minute / 60,
        )
        result = await self._consume((spec,))
        if not result.allowed:
            raise TranslationRateLimited(
                retry_after_seconds=result.retry_after_seconds,
                limit=result.limit,
                remaining=0,
                reset_after_seconds=result.retry_after_seconds,
            )
        return RateLimitInfo(
            limit=result.limit,
            remaining=result.remaining,
            reset_after_seconds=result.reset_after_seconds,
        )

    async def consume_provider_attempt(self, *, user_id: UUID) -> None:
        specs = (
            _LimitSpec(
                key=(f"{_LIMIT_KEY_PREFIX}user:{user_id}:provider:day"),
                capacity=self._user_provider_attempts_per_day,
                refill_per_second=self._user_provider_attempts_per_day / 86_400,
            ),
            _LimitSpec(
                key=f"{_LIMIT_KEY_PREFIX}global:provider:minute",
                capacity=self._global_provider_attempts_per_minute,
                refill_per_second=self._global_provider_attempts_per_minute / 60,
            ),
            _LimitSpec(
                key=f"{_LIMIT_KEY_PREFIX}global:provider:day",
                capacity=self._global_provider_attempts_per_day,
                refill_per_second=self._global_provider_attempts_per_day / 86_400,
            ),
        )
        result = await self._consume(specs)
        if not result.allowed:
            raise TranslationRateLimited(
                retry_after_seconds=result.retry_after_seconds,
                limit=result.limit,
                remaining=0,
                reset_after_seconds=result.retry_after_seconds,
            )

    async def _consume(self, specs: tuple[_LimitSpec, ...]) -> _ConsumeResult:
        args: list[str] = []
        for spec in specs:
            args.extend(
                (
                    str(spec.capacity),
                    str(spec.refill_per_second),
                    "1",
                    str(spec.ttl_seconds),
                )
            )
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS):
                result = await self._redis.eval(
                    _TOKEN_BUCKETS_SCRIPT,
                    len(specs),
                    *(spec.key for spec in specs),
                    *args,
                )
        except (RedisError, OSError, TimeoutError) as error:
            logger.warning(
                "translation_rate_limit_failed",
                error_type=type(error).__name__,
            )
            raise TranslationInfrastructureUnavailable from None

        return _ConsumeResult(
            allowed=bool(int(result[0])),
            limit=max(1, int(result[5])),
            remaining=max(0, int(result[2])),
            reset_after_seconds=max(0, int(result[3])),
            retry_after_seconds=max(1, int(result[4])),
        )
