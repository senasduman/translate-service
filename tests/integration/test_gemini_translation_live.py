import os

import pytest

from translaguard.domain.translation import LanguageCode, SourceText
from translaguard.infrastructure.gemini_translation_provider import (
    GeminiTranslationProvider,
)

pytestmark = [pytest.mark.integration, pytest.mark.gemini]


@pytest.mark.asyncio
async def test_live_gemini_english_to_turkish_translation() -> None:
    api_key = os.getenv("GEMINI_API_KEY")
    if os.getenv("GEMINI_ENABLED", "").lower() != "true" or not api_key:
        pytest.skip("an enabled Gemini backend is required")

    async with GeminiTranslationProvider(
        api_key=api_key,
        model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
        timeout_seconds=float(os.getenv("GEMINI_TIMEOUT_SECONDS", "60")),
        max_output_tokens=int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192")),
    ) as provider:
        result = await provider.translate(
            text=SourceText("Hello, how are you?"),
            source_language=LanguageCode("en"),
            target_language=LanguageCode("tr"),
        )

    assert result.provider == "gemini"
    assert result.model
    assert result.source_language == "en"
    assert result.translation.strip()
