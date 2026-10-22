"""Metadata-only structured logging and best-effort event fan-out."""

from __future__ import annotations

import structlog

from translaguard.domain.translation import (
    TranslationEvent,
    TranslationEventRecorder,
)

logger = structlog.get_logger(__name__)


class StructlogTranslationEventRecorder:
    """Emit no source text, translated text, prompts, or provider messages."""

    def __init__(self) -> None:
        self._logger = structlog.get_logger("translation")

    async def record(self, event: TranslationEvent) -> None:
        self._logger.info(
            "translation_metadata",
            user_id=str(event.user_id),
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
        )


class CompositeTranslationEventRecorder:
    """Deliver one event to every sink without letting one sink break another."""

    def __init__(self, *recorders: TranslationEventRecorder) -> None:
        self._recorders = recorders

    async def record(self, event: TranslationEvent) -> None:
        for recorder in self._recorders:
            try:
                await recorder.record(event)
            except Exception as error:  # noqa: BLE001 - sinks are best effort.
                logger.warning(
                    "translation_event_recorder_failed",
                    recorder=type(recorder).__name__,
                    error_type=type(error).__name__,
                )
