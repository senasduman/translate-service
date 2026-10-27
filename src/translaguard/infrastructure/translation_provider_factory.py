"""Construct the configured translation provider."""

from translaguard.infrastructure.gemini_translation_provider import (
    DisabledTranslationProvider,
    GeminiTranslationProvider,
)
from translaguard.infrastructure.settings import Settings


def build_translation_provider(
    settings: Settings,
) -> GeminiTranslationProvider | DisabledTranslationProvider:
    """Return a Gemini adapter or a deterministic disabled provider."""

    if not settings.gemini_enabled:
        return DisabledTranslationProvider()

    api_key = settings.gemini_api_key
    if api_key is None:
        raise RuntimeError("Gemini is enabled without an API key.")

    return GeminiTranslationProvider(
        api_key=api_key.get_secret_value(),
        model=settings.gemini_model,
        timeout_seconds=settings.gemini_timeout_seconds,
        max_output_tokens=settings.gemini_max_output_tokens,
    )
