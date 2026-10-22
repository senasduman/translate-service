import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)

from translaguard.domain.translation import (
    TranslationEvent,
    TranslationOutcome,
)
from translaguard.infrastructure.persistence.base import Base
from translaguard.infrastructure.persistence.models import (
    TranslationUsageRecord,
    UserRecord,
)
from translaguard.infrastructure.persistence.translation_usage_repository import (
    SqlAlchemyTranslationUsageRepository,
)

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        TEST_DATABASE_URL is None,
        reason="TEST_DATABASE_URL is required for PostgreSQL integration tests",
    ),
]


@pytest.fixture
async def database() -> AsyncIterator[
    tuple[SqlAlchemyTranslationUsageRepository, async_sessionmaker]
]:
    assert TEST_DATABASE_URL is not None
    engine: AsyncEngine = create_async_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=True,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await connection.execute(
                text("TRUNCATE TABLE translation_usage, refresh_sessions, users CASCADE")
            )
        yield (
            SqlAlchemyTranslationUsageRepository(session_factory),
            session_factory,
        )
    finally:
        await engine.dispose()


async def _create_user(session_factory: async_sessionmaker) -> UserRecord:
    now = datetime.now(UTC)
    user = UserRecord(
        id=uuid4(),
        username="usage.test",
        password_hash="hashed-password",
        status="active",
        created_at=now,
        updated_at=now,
    )
    async with session_factory() as db:
        db.add(user)
        await db.commit()
    return user


def _event(
    *,
    user_id: object,
    occurred_at: datetime,
    cached: bool,
    provider_attempts: int,
    input_characters: int,
    output_characters: int | None,
    input_tokens: int | None,
    output_tokens: int | None,
) -> TranslationEvent:
    return TranslationEvent(
        user_id=user_id,  # type: ignore[arg-type]
        requested_source_language="auto",
        detected_source_language="en",
        target_language="tr",
        input_characters=input_characters,
        output_characters=output_characters,
        provider="gemini",
        model="gemini-3.8-flash",
        cached=cached,
        latency_ms=20,
        outcome=TranslationOutcome.SUCCESS,
        error_code=None,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        provider_attempts=provider_attempts,
        occurred_at=occurred_at,
    )


async def test_repository_records_and_aggregates_metadata_only(
    database: tuple[SqlAlchemyTranslationUsageRepository, async_sessionmaker],
) -> None:
    repository, session_factory = database
    user = await _create_user(session_factory)
    recorded_at = datetime.combine(
        datetime.now(UTC).date(),
        time(hour=12),
        tzinfo=UTC,
    )
    await repository.record(
        _event(
            user_id=user.id,
            occurred_at=recorded_at,
            cached=False,
            provider_attempts=2,
            input_characters=5,
            output_characters=7,
            input_tokens=12,
            output_tokens=4,
        )
    )
    await repository.record(
        _event(
            user_id=user.id,
            occurred_at=recorded_at,
            cached=True,
            provider_attempts=0,
            input_characters=5,
            output_characters=7,
            input_tokens=None,
            output_tokens=None,
        )
    )

    summary = await repository.summarize(
        user_id=user.id,
        start=datetime.combine(recorded_at.date(), time.min, tzinfo=UTC),
        end=datetime.combine(recorded_at.date(), time.min, tzinfo=UTC)
        + timedelta(days=1),
    )

    assert summary.requests == 2
    assert summary.cache_hits == 1
    assert summary.provider_attempts == 2
    assert summary.input_characters == 10
    assert summary.output_characters == 14
    assert summary.input_tokens == 12
    assert summary.output_tokens == 4

    columns = {column.name for column in TranslationUsageRecord.__table__.columns}
    assert columns.isdisjoint(
        {"text", "source_text", "translated_text", "translation"}
    )
