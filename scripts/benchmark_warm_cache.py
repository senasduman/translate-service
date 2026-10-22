"""Repeatable warm-cache benchmark without Gemini or external services."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
from time import perf_counter
from uuid import UUID

from fakeredis.aioredis import FakeRedis

from translaguard.application.translate import TranslateText
from translaguard.domain.translation import (
    LanguageCode,
    ProviderTranslation,
    SourceText,
    TranslationEvent,
)
from translaguard.infrastructure.translation_cache import (
    HMACTranslationCacheKeyFactory,
    RedisEncryptedTranslationCache,
)
from translaguard.infrastructure.translation_lock import RedisTranslationLock
from translaguard.infrastructure.translation_rate_limiter import (
    RedisTranslationRateLimiter,
)

_BENCHMARK_USER_ID = UUID("00000000-0000-0000-0000-000000000001")


class CountingProvider:
    provider = "benchmark"
    model = "benchmark-model"

    def __init__(self) -> None:
        self.calls = 0

    async def translate(
        self,
        *,
        text: SourceText,
        source_language: LanguageCode | None,
        target_language: LanguageCode,
    ) -> ProviderTranslation:
        self.calls += 1
        return ProviderTranslation(
            translation="Warm cache result",
            source_language=(
                source_language.value if source_language is not None else "en"
            ),
            provider=self.provider,
            model=self.model,
            input_tokens=3,
            output_tokens=3,
        )


class NullRecorder:
    async def record(self, event: TranslationEvent) -> None:
        return None


async def run(iterations: int) -> dict[str, float | int]:
    redis = FakeRedis(decode_responses=True)
    try:
        provider = CountingProvider()
        use_case = TranslateText(
            provider=provider,
            events=NullRecorder(),
            cache=RedisEncryptedTranslationCache(redis, b"e" * 32),
            cache_keys=HMACTranslationCacheKeyFactory(b"h" * 32),
            lock=RedisTranslationLock(redis, ttl_seconds=30),
            limiter=RedisTranslationRateLimiter(
                redis,
                user_requests_per_minute=10_000,
                user_provider_attempts_per_day=10_000,
                global_provider_attempts_per_minute=10_000,
                global_provider_attempts_per_day=10_000,
            ),
            cache_ttl_seconds=3_600,
        )

        async def translate() -> bool:
            result = await use_case.execute(
                user_id=_BENCHMARK_USER_ID,
                text="Benchmark source text",
                source_language="en",
                target_language="tr",
            )
            return result.cached

        cold_cached = await translate()
        if cold_cached:
            raise RuntimeError("cold request unexpectedly hit the cache")
        latencies: list[float] = []
        for _ in range(iterations):
            started = perf_counter()
            warm_cached = await translate()
            latencies.append((perf_counter() - started) * 1000)
            if not warm_cached:
                raise RuntimeError("warm request unexpectedly missed the cache")
        if provider.calls != 1:
            raise RuntimeError(
                f"expected exactly one provider call, got {provider.calls}"
            )

        ordered = sorted(latencies)
        return {
            "iterations": iterations,
            "provider_calls": provider.calls,
            "cache_hits": iterations,
            "mean_ms": round(statistics.mean(ordered), 3),
            "p50_ms": round(_percentile(ordered, 0.50), 3),
            "p95_ms": round(_percentile(ordered, 0.95), 3),
            "p99_ms": round(_percentile(ordered, 0.99), 3),
            "min_ms": round(ordered[0], 3),
            "max_ms": round(ordered[-1], 3),
        }
    finally:
        await redis.aclose()


def _percentile(ordered: list[float], fraction: float) -> float:
    if len(ordered) == 1:
        return ordered[0]
    index = round((len(ordered) - 1) * fraction)
    return ordered[index]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark the encrypted Redis warm-cache path with fakeredis."
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=200,
        help="number of warm requests to measure (default: 200)",
    )
    args = parser.parse_args()
    if args.iterations < 1:
        raise SystemExit("--iterations must be positive")
    print(json.dumps(asyncio.run(run(args.iterations)), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
