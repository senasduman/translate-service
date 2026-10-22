"""Application use case for authenticated single-text translation."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from time import perf_counter
from uuid import UUID, uuid4

import structlog

from translaguard.domain.translation import (
    AUTO_LANGUAGE,
    SUPPORTED_LANGUAGE_CODES,
    TRANSLATION_PROMPT_VERSION,
    CachedTranslation,
    LanguageCode,
    ProviderTranslation,
    RateLimitInfo,
    SourceEqualsTarget,
    SourceText,
    TranslatedText,
    TranslationCache,
    TranslationCacheKeyFactory,
    TranslationError,
    TranslationEvent,
    TranslationEventRecorder,
    TranslationInfrastructureUnavailable,
    TranslationLock,
    TranslationLockToken,
    TranslationOutcome,
    TranslationProvider,
    TranslationProviderUnavailable,
    TranslationRateLimiter,
    TranslationResponseInvalid,
    TranslationResult,
    UnsupportedLanguage,
    parse_source_language,
)

logger = structlog.get_logger(__name__)

Sleep = Callable[[float], Awaitable[None]]
Jitter = Callable[[], float]
_POLL_INTERVAL_SECONDS = 0.05


@dataclass(slots=True)
class _AttemptState:
    count: int = 0


class TranslateText:
    """Validate a request, use cache and budgets, and call one provider."""

    def __init__(
        self,
        *,
        provider: TranslationProvider,
        events: TranslationEventRecorder,
        cache: TranslationCache | None = None,
        cache_keys: TranslationCacheKeyFactory | None = None,
        lock: TranslationLock | None = None,
        limiter: TranslationRateLimiter | None = None,
        cache_ttl_seconds: int = 86_400,
        lock_wait_seconds: float = 30.0,
        max_attempts: int = 3,
        retry_base_seconds: float = 0.25,
        retry_max_seconds: float = 2.0,
        sleep: Sleep = asyncio.sleep,
        jitter: Jitter = random.random,
    ) -> None:
        if cache is not None and cache_keys is None:
            raise ValueError("cache_keys is required when cache is configured")
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        if cache_ttl_seconds < 1:
            raise ValueError("cache_ttl_seconds must be positive")
        if lock_wait_seconds < 0:
            raise ValueError("lock_wait_seconds must not be negative")
        if retry_base_seconds < 0 or retry_max_seconds < 0:
            raise ValueError("retry delays must not be negative")
        self._provider = provider
        self._events = events
        self._cache = cache
        self._cache_keys = cache_keys
        self._lock = lock
        self._limiter = limiter
        self._cache_ttl_seconds = cache_ttl_seconds
        self._lock_wait_seconds = lock_wait_seconds
        self._max_attempts = max_attempts
        self._retry_base_seconds = retry_base_seconds
        self._retry_max_seconds = retry_max_seconds
        self._sleep = sleep
        self._jitter = jitter

    async def execute(
        self,
        *,
        user_id: UUID,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationResult:
        source_text = SourceText(text)
        requested_source = parse_source_language(source_language)
        target = LanguageCode.parse(target_language)
        if requested_source is not None and requested_source == target:
            raise SourceEqualsTarget

        requested_source_value = (
            AUTO_LANGUAGE if requested_source is None else requested_source.value
        )
        started = perf_counter()
        attempts = _AttemptState()
        rate_limit: RateLimitInfo | None = None
        cache_key: str | None = None
        lock_token: TranslationLockToken | None = None

        try:
            if self._limiter is not None:
                rate_limit = await self._limiter.consume_user_request(user_id=user_id)

            cache_key = self._cache_key(
                source_text=source_text,
                requested_source=requested_source_value,
                target=target,
            )
            cached = await self._get_cached(cache_key, requested_source)
            if cached is not None:
                result = self._result_from_cache(
                    cached=cached,
                    target=target,
                    source_text=source_text,
                    started=started,
                    rate_limit=rate_limit,
                )
                await self._record_success(
                    result=result,
                    user_id=user_id,
                    requested_source_language=requested_source_value,
                    provider_attempts=0,
                )
                return result

            if cache_key is not None and self._lock is not None:
                lock_token = await self._lock.acquire(cache_key)
                if lock_token is None:
                    cached, lock_token = await self._wait_for_cache_or_lock(
                        cache_key=cache_key,
                        requested_source=requested_source,
                    )
                    if cached is not None:
                        result = self._result_from_cache(
                            cached=cached,
                            target=target,
                            source_text=source_text,
                            started=started,
                            rate_limit=rate_limit,
                        )
                        await self._record_success(
                            result=result,
                            user_id=user_id,
                            requested_source_language=requested_source_value,
                            provider_attempts=0,
                        )
                        return result

                cached = await self._get_cached(cache_key, requested_source)
                if cached is not None:
                    result = self._result_from_cache(
                        cached=cached,
                        target=target,
                        source_text=source_text,
                        started=started,
                        rate_limit=rate_limit,
                    )
                    await self._record_success(
                        result=result,
                        user_id=user_id,
                        requested_source_language=requested_source_value,
                        provider_attempts=0,
                    )
                    return result

            provider_result = await self._call_provider_with_retries(
                user_id=user_id,
                source_text=source_text,
                requested_source=requested_source,
                target=target,
                attempts=attempts,
            )
            result = self._result_from_provider(
                provider_result=provider_result,
                requested_source=requested_source,
                target=target,
                source_text=source_text,
                started=started,
                rate_limit=rate_limit,
            )
            if cache_key is not None:
                await self._store_cached(cache_key, result)
            await self._record_success(
                result=result,
                user_id=user_id,
                requested_source_language=requested_source_value,
                provider_attempts=attempts.count,
            )
            return result
        except TranslationError as error:
            await self._record_failure(
                user_id=user_id,
                requested_source_language=requested_source_value,
                target_language=target.value,
                input_characters=len(source_text.value),
                error=error,
                latency_ms=round((perf_counter() - started) * 1000),
                provider_attempts=attempts.count,
            )
            raise
        except Exception:  # noqa: BLE001 - adapter boundaries must not leak.
            safe_error = TranslationProviderUnavailable()
            await self._record_failure(
                user_id=user_id,
                requested_source_language=requested_source_value,
                target_language=target.value,
                input_characters=len(source_text.value),
                error=safe_error,
                latency_ms=round((perf_counter() - started) * 1000),
                provider_attempts=attempts.count,
            )
            raise safe_error from None
        finally:
            if lock_token is not None:
                with suppress(Exception):
                    await lock_token.release()

    def _cache_key(
        self,
        *,
        source_text: SourceText,
        requested_source: str,
        target: LanguageCode,
    ) -> str | None:
        if self._cache is None or self._cache_keys is None:
            return None
        return self._cache_keys.create(
            text=source_text,
            source_language=requested_source,
            target_language=target,
            provider=self._provider.provider,
            model=self._provider.model,
            prompt_version=getattr(
                self._provider,
                "prompt_version",
                TRANSLATION_PROMPT_VERSION,
            ),
        )

    async def _get_cached(
        self,
        cache_key: str | None,
        requested_source: LanguageCode | None,
    ) -> CachedTranslation | None:
        if cache_key is None or self._cache is None:
            return None
        try:
            cached = await self._cache.get(cache_key)
        except Exception as error:  # noqa: BLE001 - cache reads are best effort.
            logger.warning(
                "translation_cache_read_failed",
                error_type=type(error).__name__,
            )
            return None
        if cached is None:
            return None
        try:
            source = LanguageCode.parse(cached.source_language)
            TranslatedText(cached.translation)
        except TranslationError:
            await self._delete_cached(cache_key)
            return None
        if requested_source is not None and source != requested_source:
            await self._delete_cached(cache_key)
            return None
        return cached

    async def _wait_for_cache_or_lock(
        self,
        *,
        cache_key: str,
        requested_source: LanguageCode | None,
    ) -> tuple[CachedTranslation | None, TranslationLockToken | None]:
        if self._lock is None:
            raise TranslationInfrastructureUnavailable
        deadline = perf_counter() + self._lock_wait_seconds
        while True:
            cached = await self._get_cached(cache_key, requested_source)
            if cached is not None:
                return cached, None
            remaining = deadline - perf_counter()
            if remaining <= 0:
                raise TranslationInfrastructureUnavailable
            await asyncio.sleep(min(_POLL_INTERVAL_SECONDS, remaining))
            token = await self._lock.acquire(cache_key)
            if token is not None:
                return None, token

    async def _call_provider_with_retries(
        self,
        *,
        user_id: UUID,
        source_text: SourceText,
        requested_source: LanguageCode | None,
        target: LanguageCode,
        attempts: _AttemptState,
    ) -> ProviderTranslation:
        for attempt in range(1, self._max_attempts + 1):
            if self._limiter is not None:
                await self._limiter.consume_provider_attempt(user_id=user_id)
            attempts.count += 1
            try:
                return await self._provider.translate(
                    text=source_text,
                    source_language=requested_source,
                    target_language=target,
                )
            except TranslationProviderUnavailable:
                if attempt >= self._max_attempts:
                    raise
                await self._sleep(self._retry_delay(attempt))
            except TranslationError:
                raise
            except Exception:  # noqa: BLE001 - adapters may still fail unexpectedly.
                if attempt >= self._max_attempts:
                    raise TranslationProviderUnavailable from None
                await self._sleep(self._retry_delay(attempt))
        raise AssertionError("retry loop did not return or raise")

    def _retry_delay(self, retry_number: int) -> float:
        base = min(
            self._retry_base_seconds * (2 ** (retry_number - 1)),
            self._retry_max_seconds,
        )
        return base * (0.5 + 0.5 * min(1.0, max(0.0, self._jitter())))

    def _result_from_provider(
        self,
        *,
        provider_result: ProviderTranslation,
        requested_source: LanguageCode | None,
        target: LanguageCode,
        source_text: SourceText,
        started: float,
        rate_limit: RateLimitInfo | None,
    ) -> TranslationResult:
        detected_source = _validated_provider_language(provider_result.source_language)
        if requested_source is not None and detected_source != requested_source:
            raise TranslationResponseInvalid
        translation = TranslatedText(provider_result.translation)
        return TranslationResult(
            id=uuid4(),
            translation=translation,
            source_language=detected_source,
            target_language=target,
            provider=provider_result.provider,
            model=provider_result.model,
            cached=False,
            latency_ms=round((perf_counter() - started) * 1000),
            input_characters=len(source_text.value),
            input_tokens=provider_result.input_tokens,
            output_tokens=provider_result.output_tokens,
            rate_limit=rate_limit,
        )

    def _result_from_cache(
        self,
        *,
        cached: CachedTranslation,
        target: LanguageCode,
        source_text: SourceText,
        started: float,
        rate_limit: RateLimitInfo | None,
    ) -> TranslationResult:
        return TranslationResult(
            id=uuid4(),
            translation=TranslatedText(cached.translation),
            source_language=LanguageCode.parse(cached.source_language),
            target_language=target,
            provider=cached.provider,
            model=cached.model,
            cached=True,
            latency_ms=round((perf_counter() - started) * 1000),
            input_characters=len(source_text.value),
            input_tokens=None,
            output_tokens=None,
            rate_limit=rate_limit,
        )

    async def _store_cached(
        self,
        cache_key: str,
        result: TranslationResult,
    ) -> None:
        if self._cache is None:
            return
        try:
            await self._cache.put(
                cache_key,
                CachedTranslation(
                    translation=result.translation.value,
                    source_language=result.source_language.value,
                    provider=result.provider,
                    model=result.model,
                ),
                ttl_seconds=self._cache_ttl_seconds,
            )
        except Exception as error:  # noqa: BLE001 - cache writes are best effort.
            logger.warning(
                "translation_cache_write_failed",
                error_type=type(error).__name__,
            )

    async def _delete_cached(self, cache_key: str) -> None:
        if self._cache is None:
            return
        with suppress(Exception):
            await self._cache.delete(cache_key)

    async def _record_success(
        self,
        *,
        result: TranslationResult,
        user_id: UUID,
        requested_source_language: str,
        provider_attempts: int,
    ) -> None:
        await self._record_event(
            user_id=user_id,
            requested_source_language=requested_source_language,
            detected_source_language=result.source_language.value,
            target_language=result.target_language.value,
            input_characters=result.input_characters,
            output_characters=len(result.translation.value),
            provider=result.provider,
            model=result.model,
            cached=result.cached,
            latency_ms=result.latency_ms,
            outcome=TranslationOutcome.SUCCESS,
            error_code=None,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            provider_attempts=provider_attempts,
        )

    async def _record_failure(
        self,
        *,
        user_id: UUID,
        requested_source_language: str,
        target_language: str,
        input_characters: int,
        error: TranslationError,
        latency_ms: int,
        provider_attempts: int,
    ) -> None:
        await self._record_event(
            user_id=user_id,
            requested_source_language=requested_source_language,
            detected_source_language=None,
            target_language=target_language,
            input_characters=input_characters,
            output_characters=None,
            provider=self._provider.provider,
            model=self._provider.model,
            cached=False,
            latency_ms=latency_ms,
            outcome=TranslationOutcome.ERROR,
            error_code=error.code,
            input_tokens=None,
            output_tokens=None,
            provider_attempts=provider_attempts,
        )

    async def _record_event(
        self,
        *,
        user_id: UUID,
        requested_source_language: str,
        detected_source_language: str | None,
        target_language: str,
        input_characters: int,
        output_characters: int | None,
        provider: str,
        model: str,
        cached: bool,
        latency_ms: int,
        outcome: TranslationOutcome,
        error_code: str | None,
        input_tokens: int | None,
        output_tokens: int | None,
        provider_attempts: int,
    ) -> None:
        event = TranslationEvent(
            user_id=user_id,
            requested_source_language=requested_source_language,
            detected_source_language=detected_source_language,
            target_language=target_language,
            input_characters=input_characters,
            output_characters=output_characters,
            provider=provider,
            model=model,
            cached=cached,
            latency_ms=latency_ms,
            outcome=outcome,
            error_code=error_code,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider_attempts=provider_attempts,
        )
        # Metadata delivery is best effort and must not change the result.
        with suppress(Exception):
            await self._events.record(event)


def _validated_provider_language(value: str) -> LanguageCode:
    if not isinstance(value, str):
        raise TranslationResponseInvalid
    normalized = value.strip().lower()
    if normalized not in SUPPORTED_LANGUAGE_CODES:
        raise TranslationResponseInvalid
    try:
        return LanguageCode(normalized)
    except UnsupportedLanguage:
        raise TranslationResponseInvalid from None


__all__ = ["TranslateText"]
