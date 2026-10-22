"""Redis distributed lock with owner-token release."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from translaguard.domain.translation import (
    TranslationInfrastructureUnavailable,
    TranslationLockToken,
)

logger = structlog.get_logger(__name__)

_LOCK_KEY_PREFIX = "translation:lock:v1:"
_RELEASE_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""
_OPERATION_TIMEOUT_SECONDS = 3.0


class _RedisTranslationLockToken:
    def __init__(self, *, redis: Redis, key: str, token: str) -> None:
        self._redis = redis
        self._key = key
        self._token = token

    async def release(self) -> None:
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS):
                await self._redis.eval(
                    _RELEASE_SCRIPT,
                    1,
                    self._key,
                    self._token,
                )
        except (RedisError, OSError, TimeoutError) as error:
            # The short TTL still prevents an indefinite lock.
            logger.warning(
                "translation_lock_release_failed",
                error_type=type(error).__name__,
            )


class RedisTranslationLock:
    """Acquire a short-lived lock with SET NX PX."""

    def __init__(self, redis: Redis, *, ttl_seconds: int) -> None:
        if ttl_seconds < 1:
            raise ValueError("lock TTL must be positive")
        self._redis = redis
        self._ttl_milliseconds = ttl_seconds * 1000

    async def acquire(self, key: str) -> TranslationLockToken | None:
        redis_key = _LOCK_KEY_PREFIX + key
        token = uuid4().hex
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS):
                acquired = await self._redis.set(
                    redis_key,
                    token,
                    nx=True,
                    px=self._ttl_milliseconds,
                )
        except (RedisError, OSError, TimeoutError) as error:
            logger.warning(
                "translation_lock_acquire_failed",
                error_type=type(error).__name__,
            )
            raise TranslationInfrastructureUnavailable from None
        if not acquired:
            return None
        return _RedisTranslationLockToken(
            redis=self._redis,
            key=redis_key,
            token=token,
        )
