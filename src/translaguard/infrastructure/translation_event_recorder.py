"""Metadata-only structured logging for translation events."""

from __future__ import annotations

import structlog

from translaguard.domain.translation import TranslationEvent


class StructlogTranslationEventRecorder:
    """Emit no source text, translated text, prompts, or provider messages."""

    def __init__(self) -> None:
        self._logger = structlog.get_logger("translation")

    def record(self, event: TranslationEvent) -> None:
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
        )
