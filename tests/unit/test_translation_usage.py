from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from translaguard.application.translation_usage import GetTranslationUsage
from translaguard.domain.translation import (
    TranslationEvent,
    TranslationUsageCounts,
    TranslationUsageUnavailable,
)


class FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 10, 22, 15, 30, tzinfo=UTC)


class FakeUsageRepository:
    def __init__(
        self,
        *,
        fail: bool = False,
    ) -> None:
        self.fail = fail
        self.calls: list[tuple[UUID, datetime, datetime]] = []

    async def record(self, event: TranslationEvent) -> None:
        return None

    async def summarize(
        self,
        *,
        user_id: UUID,
        start: datetime,
        end: datetime,
    ) -> TranslationUsageCounts:
        self.calls.append((user_id, start, end))
        if self.fail:
            raise TranslationUsageUnavailable
        return TranslationUsageCounts(
            requests=4,
            cache_hits=2,
            provider_attempts=3,
            input_characters=20,
            output_characters=24,
            input_tokens=30,
            output_tokens=12,
        )


async def test_usage_summary_uses_the_current_utc_day() -> None:
    repository = FakeUsageRepository()
    user_id = uuid4()
    use_case = GetTranslationUsage(repository=repository, clock=FixedClock())

    summary = await use_case.execute(user_id=user_id)

    assert summary.date.isoformat() == "2026-10-22"
    assert summary.requests == 4
    assert summary.cache_hits == 2
    assert summary.provider_attempts == 3
    assert summary.input_characters == 20
    assert summary.output_characters == 24
    assert summary.input_tokens == 30
    assert summary.output_tokens == 12
    assert repository.calls == [
        (
            user_id,
            datetime(2026, 10, 22, 0, 0, tzinfo=UTC),
            datetime(2026, 10, 23, 0, 0, tzinfo=UTC),
        )
    ]


async def test_usage_storage_failure_is_sanitized() -> None:
    use_case = GetTranslationUsage(
        repository=FakeUsageRepository(fail=True),
        clock=FixedClock(),
    )

    with pytest.raises(TranslationUsageUnavailable):
        await use_case.execute(user_id=uuid4())
