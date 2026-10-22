"""Application use case for metadata-only translation usage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from translaguard.domain.authentication import Clock
from translaguard.domain.translation import (
    TranslationUsageCounts,
    TranslationUsageRepository,
)


@dataclass(frozen=True, slots=True)
class TranslationUsageSummary:
    date: date
    requests: int
    cache_hits: int
    provider_attempts: int
    input_characters: int
    output_characters: int
    input_tokens: int
    output_tokens: int


class GetTranslationUsage:
    """Return today's aggregate without source or translated text."""

    def __init__(
        self,
        *,
        repository: TranslationUsageRepository,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._clock = clock

    async def execute(self, *, user_id: UUID) -> TranslationUsageSummary:
        now = self._clock.now()
        start = datetime.combine(now.date(), time.min, tzinfo=UTC)
        counts = await self._repository.summarize(
            user_id=user_id,
            start=start,
            end=start + timedelta(days=1),
        )
        return _summary(date=start.date(), counts=counts)


def _summary(
    *,
    date: date,
    counts: TranslationUsageCounts,
) -> TranslationUsageSummary:
    return TranslationUsageSummary(
        date=date,
        requests=counts.requests,
        cache_hits=counts.cache_hits,
        provider_attempts=counts.provider_attempts,
        input_characters=counts.input_characters,
        output_characters=counts.output_characters,
        input_tokens=counts.input_tokens,
        output_tokens=counts.output_tokens,
    )
