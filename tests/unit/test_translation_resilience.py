import asyncio
from uuid import uuid4

import pytest
from fakeredis.aioredis import FakeRedis

from translaguard.application.translate import TranslateText
from translaguard.domain.translation import (
    CachedTranslation,
    LanguageCode,
    ProviderTranslation,
    RateLimitInfo,
    SourceText,
    TranslationEvent,
    TranslationProviderQuotaExhausted,
    TranslationProviderUnavailable,
    TranslationRateLimited,
    TranslationResponseInvalid,
)
from translaguard.infrastructure.translation_cache import (
    HMACTranslationCacheKeyFactory,
    RedisEncryptedTranslationCache,
)
from translaguard.infrastructure.translation_lock import RedisTranslationLock

HMAC_KEY = b"h" * 32
ENCRYPTION_KEY = b"e" * 32


class FakeProvider:
    provider = "gemini"
    model = "gemini-3.8-flash"

    def __init__(
        self,
        *,
        failures: int = 0,
        delay: float = 0.0,
        error: Exception | None = None,
    ) -> None:
        self.failures = failures
        self.delay = delay
        self.error = error
        self.calls: list[SourceText] = []

    async def translate(
        self,
        *,
        text: SourceText,
        source_language: LanguageCode | None,
        target_language: LanguageCode,
    ) -> ProviderTranslation:
        self.calls.append(text)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        if len(self.calls) <= self.failures:
            raise TranslationProviderUnavailable
        return ProviderTranslation(
            translation="Merhaba",
            source_language=(
                source_language.value if source_language is not None else "en"
            ),
            provider=self.provider,
            model=self.model,
            input_tokens=12,
            output_tokens=4,
        )


class FakeCache:
    def __init__(
        self,
        *,
        fail_get: bool = False,
        fail_put: bool = False,
    ) -> None:
        self.values: dict[str, CachedTranslation] = {}
        self.fail_get = fail_get
        self.fail_put = fail_put
        self.gets = 0
        self.puts = 0

    async def get(self, key: str) -> CachedTranslation | None:
        self.gets += 1
        if self.fail_get:
            raise RuntimeError("cache unavailable")
        return self.values.get(key)

    async def put(
        self,
        key: str,
        value: CachedTranslation,
        *,
        ttl_seconds: int,
    ) -> None:
        self.puts += 1
        if self.fail_put:
            raise RuntimeError("cache unavailable")
        self.values[key] = value

    async def delete(self, key: str) -> None:
        self.values.pop(key, None)


class FakeLimiter:
    def __init__(self) -> None:
        self.user_requests = 0
        self.provider_attempts = 0

    async def consume_user_request(self, *, user_id: object) -> RateLimitInfo:
        self.user_requests += 1
        return RateLimitInfo(
            limit=30,
            remaining=30 - self.user_requests,
            reset_after_seconds=60,
        )

    async def consume_provider_attempt(self, *, user_id: object) -> None:
        self.provider_attempts += 1


class RejectingLimiter:
    async def consume_user_request(self, *, user_id: object) -> RateLimitInfo:
        raise TranslationRateLimited(
            retry_after_seconds=17,
            limit=30,
            remaining=0,
            reset_after_seconds=17,
        )

    async def consume_provider_attempt(self, *, user_id: object) -> None:
        raise AssertionError("provider budget must not be consumed")


class Recorder:
    def __init__(self) -> None:
        self.events: list[TranslationEvent] = []

    async def record(self, event: TranslationEvent) -> None:
        self.events.append(event)


async def no_sleep(_: float) -> None:
    return None


def key_factory() -> HMACTranslationCacheKeyFactory:
    return HMACTranslationCacheKeyFactory(HMAC_KEY)


async def test_retries_transient_provider_failures_with_jitter() -> None:
    provider = FakeProvider(failures=2)
    recorder = Recorder()
    sleeps: list[float] = []

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    use_case = TranslateText(
        provider=provider,
        events=recorder,
        max_attempts=3,
        retry_base_seconds=0.1,
        retry_max_seconds=1.0,
        sleep=record_sleep,
        jitter=lambda: 0.0,
    )

    result = await use_case.execute(
        user_id=uuid4(),
        text="Hello",
        source_language="en",
        target_language="tr",
    )

    assert result.translation.value == "Merhaba"
    assert len(provider.calls) == 3
    assert sleeps == pytest.approx([0.05, 0.1])
    assert recorder.events[0].provider_attempts == 3


async def test_provider_budget_consumes_once_per_provider_attempt() -> None:
    provider = FakeProvider(failures=2)
    limiter = FakeLimiter()
    use_case = TranslateText(
        provider=provider,
        events=Recorder(),
        limiter=limiter,  # type: ignore[arg-type]
        max_attempts=3,
        sleep=no_sleep,
        jitter=lambda: 0.0,
    )

    await use_case.execute(
        user_id=uuid4(),
        text="Hello",
        source_language="en",
        target_language="tr",
    )

    assert limiter.user_requests == 1
    assert limiter.provider_attempts == 3


async def test_exhausted_retries_are_sanitized_and_recorded() -> None:
    provider = FakeProvider(failures=3)
    recorder = Recorder()
    use_case = TranslateText(
        provider=provider,
        events=recorder,
        max_attempts=3,
        sleep=no_sleep,
        jitter=lambda: 0.0,
    )

    with pytest.raises(TranslationProviderUnavailable):
        await use_case.execute(
            user_id=uuid4(),
            text="secret source",
            source_language="en",
            target_language="tr",
        )

    assert len(provider.calls) == 3
    event = recorder.events[0]
    assert event.error_code == "TRANSLATION_PROVIDER_UNAVAILABLE"
    assert event.provider_attempts == 3
    assert "secret source" not in repr(event)


async def test_invalid_provider_output_is_not_retried() -> None:
    provider = FakeProvider(error=TranslationResponseInvalid())
    use_case = TranslateText(
        provider=provider,
        events=Recorder(),
        max_attempts=3,
        sleep=no_sleep,
        jitter=lambda: 0.0,
    )

    with pytest.raises(TranslationResponseInvalid):
        await use_case.execute(
            user_id=uuid4(),
            text="Hello",
            source_language="en",
            target_language="tr",
        )

    assert len(provider.calls) == 1


async def test_provider_quota_error_is_not_retried() -> None:
    provider = FakeProvider(error=TranslationProviderQuotaExhausted())
    recorder = Recorder()
    use_case = TranslateText(
        provider=provider,
        events=recorder,
        max_attempts=3,
        sleep=no_sleep,
        jitter=lambda: 0.0,
    )

    with pytest.raises(TranslationProviderQuotaExhausted):
        await use_case.execute(
            user_id=uuid4(),
            text="Hello",
            source_language="en",
            target_language="tr",
        )

    assert len(provider.calls) == 1
    assert recorder.events[0].error_code == "TRANSLATION_PROVIDER_QUOTA_EXHAUSTED"
    assert recorder.events[0].provider_attempts == 1


async def test_warm_cache_hit_skips_provider_and_provider_budget() -> None:
    provider = FakeProvider()
    cache = FakeCache()
    limiter = FakeLimiter()
    recorder = Recorder()
    use_case = TranslateText(
        provider=provider,
        events=recorder,
        cache=cache,  # type: ignore[arg-type]
        cache_keys=key_factory(),
        limiter=limiter,  # type: ignore[arg-type]
        sleep=no_sleep,
    )
    user_id = uuid4()

    first = await use_case.execute(
        user_id=user_id,
        text="Hello",
        source_language="auto",
        target_language="tr",
    )
    second = await use_case.execute(
        user_id=user_id,
        text="Hello",
        source_language="auto",
        target_language="tr",
    )

    assert first.cached is False
    assert second.cached is True
    assert second.translation.value == "Merhaba"
    assert second.input_tokens is None
    assert len(provider.calls) == 1
    assert limiter.user_requests == 2
    assert limiter.provider_attempts == 1
    assert cache.puts == 1
    assert [event.cached for event in recorder.events] == [False, True]
    assert [event.provider_attempts for event in recorder.events] == [1, 0]


async def test_concurrent_identical_misses_call_provider_once() -> None:
    redis = FakeRedis(decode_responses=True)
    try:
        provider = FakeProvider(delay=0.15)
        cache = RedisEncryptedTranslationCache(redis, ENCRYPTION_KEY)
        lock = RedisTranslationLock(redis, ttl_seconds=30)
        limiter = FakeLimiter()
        use_case = TranslateText(
            provider=provider,
            events=Recorder(),
            cache=cache,
            cache_keys=key_factory(),
            lock=lock,
            limiter=limiter,  # type: ignore[arg-type]
            lock_wait_seconds=2.0,
        )

        first, second = await asyncio.gather(
            use_case.execute(
                user_id=uuid4(),
                text="Hello",
                source_language="en",
                target_language="tr",
            ),
            use_case.execute(
                user_id=uuid4(),
                text="Hello",
                source_language="en",
                target_language="tr",
            ),
        )

        assert len(provider.calls) == 1
        assert limiter.provider_attempts == 1
        assert {first.cached, second.cached} == {False, True}
        assert first.translation.value == second.translation.value == "Merhaba"
    finally:
        await redis.aclose()


async def test_cache_failures_are_best_effort() -> None:
    provider = FakeProvider()
    cache = FakeCache(fail_get=True, fail_put=True)
    use_case = TranslateText(
        provider=provider,
        events=Recorder(),
        cache=cache,  # type: ignore[arg-type]
        cache_keys=key_factory(),
        sleep=no_sleep,
    )

    result = await use_case.execute(
        user_id=uuid4(),
        text="Hello",
        source_language="en",
        target_language="tr",
    )

    assert result.translation.value == "Merhaba"
    assert result.cached is False
    assert len(provider.calls) == 1


async def test_request_rate_limit_records_error_without_provider_call() -> None:
    provider = FakeProvider()
    recorder = Recorder()
    use_case = TranslateText(
        provider=provider,
        events=recorder,
        limiter=RejectingLimiter(),  # type: ignore[arg-type]
    )

    with pytest.raises(TranslationRateLimited) as raised:
        await use_case.execute(
            user_id=uuid4(),
            text="Hello",
            source_language="en",
            target_language="tr",
        )

    assert raised.value.retry_after_seconds == 17
    assert provider.calls == []
    event = recorder.events[0]
    assert event.error_code == "TRANSLATION_RATE_LIMITED"
    assert event.provider_attempts == 0
