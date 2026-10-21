from uuid import uuid4

from structlog.testing import capture_logs

from translaguard.domain.translation import (
    TranslationEvent,
    TranslationOutcome,
)
from translaguard.infrastructure.translation_event_recorder import (
    StructlogTranslationEventRecorder,
)


def test_records_metadata_only_fields() -> None:
    event = TranslationEvent(
        user_id=uuid4(),
        requested_source_language="auto",
        detected_source_language="en",
        target_language="tr",
        input_characters=5,
        output_characters=7,
        provider="gemini",
        model="gemini-3.8-flash",
        cached=False,
        latency_ms=42,
        outcome=TranslationOutcome.SUCCESS,
        error_code=None,
        input_tokens=12,
        output_tokens=4,
    )

    with capture_logs() as logs:
        StructlogTranslationEventRecorder().record(event)

    assert len(logs) == 1
    record = logs[0]
    assert record["event"] == "translation_metadata"
    assert record["user_id"] == str(event.user_id)
    assert record["detected_source_language"] == "en"
    assert record["target_language"] == "tr"
    assert record["outcome"] == "success"
    assert "text" not in record
    assert "translation" not in record
    assert "prompt" not in record
