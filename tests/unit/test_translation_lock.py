from collections.abc import AsyncIterator

import pytest
from fakeredis.aioredis import FakeRedis
from redis.exceptions import RedisError

from translaguard.domain.translation import TranslationInfrastructureUnavailable
from translaguard.infrastructure.translation_lock import RedisTranslationLock


class FailingRedis:
    async def set(self, *args: object, **kwargs: object) -> object:
        raise RedisError("redis unavailable")


@pytest.fixture
async def redis() -> AsyncIterator[FakeRedis]:
    client = FakeRedis(decode_responses=True)
    try:
        yield client
    finally:
        await client.aclose()


async def test_only_one_holder_can_acquire_and_release(redis: FakeRedis) -> None:
    lock = RedisTranslationLock(redis, ttl_seconds=30)
    key = "translation:cache:v1:abc"

    first = await lock.acquire(key)
    second = await lock.acquire(key)

    assert first is not None
    assert second is None
    ttl = await redis.pttl("translation:lock:v1:" + key)
    assert 0 < ttl <= 30_000

    await first.release()

    third = await lock.acquire(key)
    assert third is not None
    await third.release()


async def test_release_does_not_delete_another_owners_lock(redis: FakeRedis) -> None:
    lock = RedisTranslationLock(redis, ttl_seconds=30)
    key = "translation:cache:v1:abc"
    token = await lock.acquire(key)
    assert token is not None
    redis_key = "translation:lock:v1:" + key
    await redis.set(redis_key, "another-owner", px=30_000)

    await token.release()

    assert await redis.get(redis_key) == "another-owner"


async def test_redis_failure_fails_closed() -> None:
    lock = RedisTranslationLock(FailingRedis(), ttl_seconds=30)  # type: ignore[arg-type]

    with pytest.raises(TranslationInfrastructureUnavailable):
        await lock.acquire("translation:cache:v1:abc")
