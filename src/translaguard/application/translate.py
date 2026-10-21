"""Application use case for authenticated single-text translation."""

from __future__ import annotations

from contextlib import suppress
from time import perf_counter
from uuid import UUID, uuid4

from translaguard.domain.translation import (
    AUTO_LANGUAGE,
    SUPPORTED_LANGUAGE_CODES,
    LanguageCode,
    SourceEqualsTarget,
    SourceText,
    TranslatedText,
    TranslationError,
    TranslationEvent,
    TranslationEventRecorder,
    TranslationOutcome,
    TranslationProvider,
    TranslationProviderUnavailable,
    TranslationResponseInvalid,
    TranslationResult,
    UnsupportedLanguage,
    parse_source_language,
)


class TranslateText:
    """Validate a request, call one provider, and emit metadata only."""

    def __init__(
        self,
        *,
        provider: TranslationProvider,
        events: TranslationEventRecorder,
    ) -> None:
        self._provider = provider
        self._events = events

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

        try:
            provider_result = await self._provider.translate(
                text=source_text,
                source_language=requested_source,
                target_language=target,
            )
            detected_source = _validated_provider_language(
                provider_result.source_language
            )
            if requested_source is not None and detected_source != requested_source:
                raise TranslationResponseInvalid

            translation = TranslatedText(provider_result.translation)
            latency_ms = round((perf_counter() - started) * 1000)
            result = TranslationResult(
                id=uuid4(),
                translation=translation,
                source_language=detected_source,
                target_language=target,
                provider=provider_result.provider,
                model=provider_result.model,
                cached=False,
                latency_ms=latency_ms,
                input_characters=len(source_text.value),
                input_tokens=provider_result.input_tokens,
                output_tokens=provider_result.output_tokens,
            )
        except TranslationError as error:
            self._record_event(
                user_id=user_id,
                requested_source_language=requested_source_value,
                detected_source_language=None,
                target_language=target.value,
                input_characters=len(source_text.value),
                output_characters=None,
                provider=self._provider.provider,
                model=self._provider.model,
                latency_ms=round((perf_counter() - started) * 1000),
                outcome=TranslationOutcome.ERROR,
                error_code=error.code,
                input_tokens=None,
                output_tokens=None,
            )
            raise
        except Exception:  # noqa: BLE001 - adapter boundaries must not leak.
            self._record_event(
                user_id=user_id,
                requested_source_language=requested_source_value,
                detected_source_language=None,
                target_language=target.value,
                input_characters=len(source_text.value),
                output_characters=None,
                provider=self._provider.provider,
                model=self._provider.model,
                latency_ms=round((perf_counter() - started) * 1000),
                outcome=TranslationOutcome.ERROR,
                error_code=TranslationProviderUnavailable.code,
                input_tokens=None,
                output_tokens=None,
            )
            raise TranslationProviderUnavailable from None

        self._record_event(
            user_id=user_id,
            requested_source_language=requested_source_value,
            detected_source_language=result.source_language.value,
            target_language=result.target_language.value,
            input_characters=result.input_characters,
            output_characters=len(result.translation.value),
            provider=result.provider,
            model=result.model,
            latency_ms=result.latency_ms,
            outcome=TranslationOutcome.SUCCESS,
            error_code=None,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
        return result

    def _record_event(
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
        latency_ms: int,
        outcome: TranslationOutcome,
        error_code: str | None,
        input_tokens: int | None,
        output_tokens: int | None,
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
            cached=False,
            latency_ms=latency_ms,
            outcome=outcome,
            error_code=error_code,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        # Metadata delivery is best effort and must not change the result.
        with suppress(Exception):
            self._events.record(event)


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
