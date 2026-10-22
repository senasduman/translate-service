from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from fakeredis.aioredis import FakeRedis
from redis.exceptions import RedisError

from translaguard.domain.translation import (
    TranslationInfrastructureUnavailable,
    TranslationRateLimited,
)
from translaguard.infrastructure.translation_rate_limiter import (
    RedisTranslationRateLimiter,
)


class FailingRedis:
    async def eval(self, *args: object, **kwargs: object) -> object:
        raise RedisError("redis unavailable")


def limiter(
    redis: FakeRedis,
    *,
    user_requests: int = 30,
    user_provider: int = 100,
    global_minute: int = 30,
    global_day: int = 500,
) -> RedisTranslationRateLimiter:
    return RedisTranslationRateLimiter(
        redis,
        user_requests_per_minute=user_requests,
        user_provider_attempts_per_day=user_provider,
        global_provider_attempts_per_minute=global_minute,
        global_provider_attempts_per_day=global_day,
    )


@pytest.fixture
async def redis() -> AsyncIterator[FakeRedis]:
    client = FakeRedis(decode_responses=True)
    try:
        yield client
    finally:
        await client.aclose()


async def test_user_request_bucket_returns_headers_and_429(redis: FakeRedis) -> None:
    rate_limiter = limiter(redis, user_requests=2)
    user_id = uuid4()

    first = await rate_limiter.consume_user_request(user_id=user_id)
    second = await rate_limiter.consume_user_request(user_id=user_id)

    assert first.limit == 2
    assert first.remaining == 1
    assert second.remaining == 0
    with pytest.raises(TranslationRateLimited) as raised:
        await rate_limiter.consume_user_request(user_id=user_id)
    assert raised.value.retry_after_seconds >= 1
    assert raised.value.rate_limit is not None
    assert raised.value.rate_limit.limit == 2
    assert raised.value.rate_limit.remaining == 0


async def test_global_provider_budget_is_shared(redis: FakeRedis) -> None:
    rate_limiter = limiter(redis, global_minute=1)

    await rate_limiter.consume_provider_attempt(user_id=uuid4())

    with pytest.raises(TranslationRateLimited):
        await rate_limiter.consume_provider_attempt(user_id=uuid4())


async def test_user_provider_budget_is_per_user(redis: FakeRedis) -> None:
    rate_limiter = limiter(
        redis,
        user_provider=1,
        global_minute=100,
        global_day=100,
    )
    first_user = uuid4()
    second_user = uuid4()

    await rate_limiter.consume_provider_attempt(user_id=first_user)
    with pytest.raises(TranslationRateLimited):
        await rate_limiter.consume_provider_attempt(user_id=first_user)

    await rate_limiter.consume_provider_attempt(user_id=second_user)


async def test_denied_user_budget_does_not_consume_global_budget(
    redis: FakeRedis,
) -> None:
    rate_limiter = limiter(
        redis,
        user_provider=1,
        global_minute=2,
        global_day=100,
    )
    first_user = uuid4()
    second_user = uuid4()

    await rate_limiter.consume_provider_attempt(user_id=first_user)
    with pytest.raises(TranslationRateLimited):
        await rate_limiter.consume_provider_attempt(user_id=first_user)

    # The denied first-user attempt must not spend the remaining global token.
    await rate_limiter.consume_provider_attempt(user_id=second_user)


async def test_redis_failure_fails_closed() -> None:
    rate_limiter = RedisTranslationRateLimiter(
        FailingRedis(),  # type: ignore[arg-type]
        user_requests_per_minute=30,
        user_provider_attempts_per_day=100,
        global_provider_attempts_per_minute=30,
        global_provider_attempts_per_day=500,
    )

    with pytest.raises(TranslationInfrastructureUnavailable):
        await rate_limiter.consume_user_request(user_id=uuid4())
