"""Construct the configured translation provider."""

from translaguard.infrastructure.gemini_translation_provider import (
    DisabledTranslationProvider,
    GeminiTranslationProvider,
)
from translaguard.infrastructure.groq_translation_provider import (
    GroqTranslationProvider,
)
from translaguard.infrastructure.settings import Settings


def build_translation_provider(
    settings: Settings,
) -> GeminiTranslationProvider | GroqTranslationProvider | DisabledTranslationProvider:
    """Return the configured adapter or a deterministic disabled provider."""

    selected_provider = settings.selected_translation_provider
    if selected_provider == "disabled":
        return DisabledTranslationProvider()

    if selected_provider == "groq":
        api_key = settings.groq_api_key
        if api_key is None:
            raise RuntimeError("Groq is selected without an API key.")
        return GroqTranslationProvider(
            api_key=api_key.get_secret_value(),
            model=settings.groq_model,
            timeout_seconds=settings.groq_timeout_seconds,
            max_completion_tokens=settings.groq_max_completion_tokens,
        )

    api_key = settings.gemini_api_key
    if api_key is None:
        raise RuntimeError("Gemini is selected without an API key.")
    return GeminiTranslationProvider(
        api_key=api_key.get_secret_value(),
        model=settings.gemini_model,
        timeout_seconds=settings.gemini_timeout_seconds,
        max_output_tokens=settings.gemini_max_output_tokens,
    )
