from datetime import UTC, datetime, timedelta
from uuid import uuid4

import fakeredis.aioredis
import pytest
from redis.exceptions import RedisError

from translaguard.domain.authentication import TokenDenylistUnavailable
from translaguard.infrastructure.authentication.redis_jti_denylist import (
    RedisJtiDenylist,
)

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)


async def test_revokes_jti_until_token_expiry() -> None:
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    denylist = RedisJtiDenylist(redis)
    jti = uuid4()

    try:
        await denylist.revoke(
            jti=jti,
            expires_at=NOW + timedelta(minutes=15),
            now=NOW,
        )

        assert await denylist.is_revoked(jti) is True
        ttl = await redis.ttl(f"auth:denylist:jti:{jti}")
        assert 0 < ttl <= 900
    finally:
        await redis.aclose()


async def test_unknown_jti_is_not_revoked() -> None:
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    denylist = RedisJtiDenylist(redis)

    try:
        assert await denylist.is_revoked(uuid4()) is False
    finally:
        await redis.aclose()


async def test_does_not_store_already_expired_jti() -> None:
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    denylist = RedisJtiDenylist(redis)
    jti = uuid4()

    try:
        await denylist.revoke(
            jti=jti,
            expires_at=NOW - timedelta(seconds=1),
            now=NOW,
        )

        assert await denylist.is_revoked(jti) is False
    finally:
        await redis.aclose()


class BrokenRedis:
    async def set(self, *args: object, **kwargs: object) -> None:
        raise RedisError("redis is unavailable")

    async def exists(self, *args: object, **kwargs: object) -> int:
        raise RedisError("redis is unavailable")


async def test_fails_closed_when_redis_is_unavailable() -> None:
    denylist = RedisJtiDenylist(BrokenRedis())  # type: ignore[arg-type]

    with pytest.raises(TokenDenylistUnavailable):
        await denylist.is_revoked(uuid4())

    with pytest.raises(TokenDenylistUnavailable):
        await denylist.revoke(
            jti=uuid4(),
            expires_at=NOW + timedelta(minutes=15),
            now=NOW,
        )
