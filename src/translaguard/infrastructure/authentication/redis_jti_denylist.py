"""Redis-backed access-token JTI denylist."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from translaguard.domain.authentication import TokenDenylistUnavailable

_KEY_PREFIX = "auth:denylist:jti:"


class RedisJtiDenylist:
    """Fail closed: an unavailable Redis raises instead of allowing the token."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def revoke(
        self, *, jti: UUID, expires_at: datetime, now: datetime
    ) -> None:
        ttl_seconds = int((expires_at - now).total_seconds())
        if ttl_seconds <= 0:
            return

        try:
            await self._redis.set(
                self._key(jti),
                "1",
                ex=ttl_seconds,
            )
        except RedisError as exc:
            raise TokenDenylistUnavailable from exc

    async def is_revoked(self, jti: UUID) -> bool:
        try:
            return bool(await self._redis.exists(self._key(jti)))
        except RedisError as exc:
            raise TokenDenylistUnavailable from exc

    @staticmethod
    def _key(jti: UUID) -> str:
        return f"{_KEY_PREFIX}{jti}"
