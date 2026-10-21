import os

import pytest

from translaguard.infrastructure.ollaya_translation_judge import (
    OllayaTranslationJudge,
)

pytestmark = [pytest.mark.integration, pytest.mark.ollaya]


@pytest.mark.asyncio
async def test_live_ollaya_english_to_turkish_judgment() -> None:
    api_key = os.getenv("DECISION_API_KEY")
    if os.getenv("DECISION_ENABLED", "").lower() != "true" or not api_key:
        pytest.skip("an enabled Ollaya decision backend is required")

    async with OllayaTranslationJudge(
        api_key=api_key,
        base_url=os.getenv("DECISION_BASE_URL", "http://127.0.0.1:11435"),
        model=os.getenv("DECISION_MODEL", "laya"),
    ) as judge:
        source = await judge.judge_source(
            source_text="Hello, how are you?",
            requested_source_language="en",
            target_language="tr",
        )
        quality = await judge.judge_translation(
            source_text="Hello, how are you?",
            translation="Merhaba, nasılsın?",
            detected_source_language="en",
            target_language="tr",
        )

    assert source.metadata.backend == "ollaya"
    assert source.metadata.model
    assert 0.0 <= quality.meaning_preserved.probability_true <= 1.0
