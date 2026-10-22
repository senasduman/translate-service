"""PostgreSQL persistence for metadata-only translation events."""

from __future__ import annotations

import asyncio
from datetime import datetime
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from translaguard.domain.translation import (
    TranslationEvent,
    TranslationInfrastructureUnavailable,
    TranslationUsageCounts,
    TranslationUsageUnavailable,
)
from translaguard.infrastructure.persistence.models import (
    TranslationUsageRecord,
)

_OPERATION_TIMEOUT_SECONDS = 2.0


class SqlAlchemyTranslationUsageRepository:
    """Insert metadata events and aggregate today's usage."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        timeout_seconds: float = _OPERATION_TIMEOUT_SECONDS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("usage repository timeout must be positive")
        self._session_factory = session_factory
        self._timeout_seconds = timeout_seconds

    async def record(self, event: TranslationEvent) -> None:
        try:
            async with asyncio.timeout(self._timeout_seconds):
                async with self._session_factory() as db:
                    db.add(_usage_record(event))
                    await db.commit()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            raise TranslationInfrastructureUnavailable from exc

    async def summarize(
        self,
        *,
        user_id: UUID,
        start: datetime,
        end: datetime,
    ) -> TranslationUsageCounts:
        try:
            async with asyncio.timeout(self._timeout_seconds):
                async with self._session_factory() as db:
                    row = (
                        await db.execute(
                            select(
                                func.count(TranslationUsageRecord.id).label(
                                    "requests"
                                ),
                                func.coalesce(
                                    func.sum(
                                        case(
                                            (
                                                TranslationUsageRecord.cached.is_(
                                                    True
                                                ),
                                                1,
                                            ),
                                            else_=0,
                                        )
                                    ),
                                    0,
                                ).label("cache_hits"),
                                func.coalesce(
                                    func.sum(
                                        TranslationUsageRecord.provider_attempts
                                    ),
                                    0,
                                ).label("provider_attempts"),
                                func.coalesce(
                                    func.sum(
                                        TranslationUsageRecord.input_characters
                                    ),
                                    0,
                                ).label("input_characters"),
                                func.coalesce(
                                    func.sum(
                                        TranslationUsageRecord.output_characters
                                    ),
                                    0,
                                ).label("output_characters"),
                                func.coalesce(
                                    func.sum(TranslationUsageRecord.input_tokens),
                                    0,
                                ).label("input_tokens"),
                                func.coalesce(
                                    func.sum(TranslationUsageRecord.output_tokens),
                                    0,
                                ).label("output_tokens"),
                            ).where(
                                TranslationUsageRecord.user_id == user_id,
                                TranslationUsageRecord.created_at >= start,
                                TranslationUsageRecord.created_at < end,
                            )
                        )
                    ).one()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            raise TranslationUsageUnavailable from exc

        return TranslationUsageCounts(
            requests=int(row.requests or 0),
            cache_hits=int(row.cache_hits or 0),
            provider_attempts=int(row.provider_attempts or 0),
            input_characters=int(row.input_characters or 0),
            output_characters=int(row.output_characters or 0),
            input_tokens=int(row.input_tokens or 0),
            output_tokens=int(row.output_tokens or 0),
        )


def _usage_record(event: TranslationEvent) -> TranslationUsageRecord:
    return TranslationUsageRecord(
        id=event.event_id,
        user_id=event.user_id,
        requested_source_language=event.requested_source_language,
        detected_source_language=event.detected_source_language,
        target_language=event.target_language,
        input_characters=event.input_characters,
        output_characters=event.output_characters,
        provider=event.provider,
        model=event.model,
        cached=event.cached,
        latency_ms=event.latency_ms,
        outcome=event.outcome.value,
        error_code=event.error_code,
        input_tokens=event.input_tokens,
        output_tokens=event.output_tokens,
        provider_attempts=event.provider_attempts,
        created_at=event.occurred_at,
    )
