from uuid import uuid4

from structlog.testing import capture_logs

from translaguard.domain.translation import (
    TranslationEvent,
    TranslationOutcome,
)
from translaguard.infrastructure.translation_event_recorder import (
    CompositeTranslationEventRecorder,
    StructlogTranslationEventRecorder,
)


async def test_records_metadata_only_fields() -> None:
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
        await StructlogTranslationEventRecorder().record(event)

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


async def test_composite_recorder_survives_one_failing_sink() -> None:
    event = TranslationEvent(
        user_id=uuid4(),
        requested_source_language="en",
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
        provider_attempts=1,
    )

    class FailingRecorder:
        async def record(self, event: TranslationEvent) -> None:
            raise RuntimeError("sink unavailable")

    class CapturingRecorder:
        def __init__(self) -> None:
            self.events: list[TranslationEvent] = []

        async def record(self, event: TranslationEvent) -> None:
            self.events.append(event)

    capturing = CapturingRecorder()
    recorder = CompositeTranslationEventRecorder(
        FailingRecorder(),  # type: ignore[arg-type]
        capturing,  # type: ignore[arg-type]
    )

    with capture_logs() as logs:
        await recorder.record(event)

    assert capturing.events == [event]
    assert logs[0]["event"] == "translation_event_recorder_failed"
    assert logs[0]["recorder"] == "FailingRecorder"
    assert logs[0]["error_type"] == "RuntimeError"
