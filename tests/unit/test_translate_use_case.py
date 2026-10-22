from dataclasses import asdict
from uuid import uuid4

import pytest

from translaguard.application.translate import TranslateText
from translaguard.domain.translation import (
    MAX_TRANSLATED_CHARACTERS,
    InvalidTranslationText,
    LanguageCode,
    ProviderTranslation,
    SourceEqualsTarget,
    SourceText,
    TranslationEvent,
    TranslationProviderUnavailable,
    TranslationResponseInvalid,
    TranslationUnavailable,
    UnsupportedLanguage,
)


class FakeProvider:
    provider = "fake"
    model = "fake-model"

    def __init__(
        self,
        *,
        result: ProviderTranslation | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def translate(
        self,
        *,
        text: SourceText,
        source_language: LanguageCode | None,
        target_language: LanguageCode,
    ) -> ProviderTranslation:
        self.calls.append(
            {
                "text": text.value,
                "source_language": source_language,
                "target_language": target_language,
            }
        )
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


class FakeRecorder:
    def __init__(self, *, fail: bool = False) -> None:
        self.events: list[TranslationEvent] = []
        self.fail = fail

    async def record(self, event: TranslationEvent) -> None:
        if self.fail:
            raise RuntimeError("metadata sink unavailable")
        self.events.append(event)


def provider_result(
    *,
    translation: str = "Merhaba",
    source_language: str = "en",
) -> ProviderTranslation:
    return ProviderTranslation(
        translation=translation,
        source_language=source_language,
        provider="gemini",
        model="gemini-3.8-flash",
        input_tokens=12,
        output_tokens=4,
    )


async def test_translates_and_emits_metadata_without_text() -> None:
    user_id = uuid4()
    provider = FakeProvider(result=provider_result())
    recorder = FakeRecorder()
    use_case = TranslateText(provider=provider, events=recorder)

    result = await use_case.execute(
        user_id=user_id,
        text="Hello",
        source_language="auto",
        target_language="tr",
    )

    assert result.translation.value == "Merhaba"
    assert result.source_language == LanguageCode("en")
    assert result.target_language == LanguageCode("tr")
    assert result.provider == "gemini"
    assert result.model == "gemini-3.8-flash"
    assert result.cached is False
    assert result.latency_ms >= 0
    assert result.input_characters == 5
    assert result.input_tokens == 12
    assert result.output_tokens == 4
    assert provider.calls[0]["source_language"] is None
    assert provider.calls[0]["target_language"] == LanguageCode("tr")

    assert len(recorder.events) == 1
    event = recorder.events[0]
    assert event.user_id == user_id
    assert event.requested_source_language == "auto"
    assert event.detected_source_language == "en"
    assert event.target_language == "tr"
    assert event.input_characters == 5
    assert event.output_characters == 7
    assert event.input_tokens == 12
    assert event.output_tokens == 4
    assert event.error_code is None
    assert "Hello" not in repr(asdict(event))
    assert "Merhaba" not in repr(asdict(event))


async def test_explicit_source_language_is_forwarded() -> None:
    provider = FakeProvider(result=provider_result())
    use_case = TranslateText(provider=provider, events=FakeRecorder())

    await use_case.execute(
        user_id=uuid4(),
        text="Hello",
        source_language=" EN ",
        target_language="tr",
    )

    assert provider.calls[0]["source_language"] == LanguageCode("en")


async def test_provider_failure_is_sanitized_and_recorded() -> None:
    provider = FakeProvider(error=TranslationProviderUnavailable())
    recorder = FakeRecorder()
    use_case = TranslateText(provider=provider, events=recorder)

    with pytest.raises(TranslationProviderUnavailable):
        await use_case.execute(
            user_id=uuid4(),
            text="secret source text",
            source_language="en",
            target_language="tr",
        )

    assert len(recorder.events) == 1
    assert recorder.events[0].outcome.value == "error"
    assert recorder.events[0].error_code == "TRANSLATION_PROVIDER_UNAVAILABLE"
    assert "secret source text" not in repr(asdict(recorder.events[0]))


async def test_unexpected_provider_exception_does_not_escape() -> None:
    provider = FakeProvider(error=RuntimeError("vendor detail: secret source text"))
    use_case = TranslateText(provider=provider, events=FakeRecorder())

    with pytest.raises(TranslationProviderUnavailable) as failure:
        await use_case.execute(
            user_id=uuid4(),
            text="secret source text",
            source_language="en",
            target_language="tr",
        )

    assert "vendor detail" not in str(failure.value)
    assert "secret source text" not in str(failure.value)


async def test_disabled_provider_maps_to_unavailable() -> None:
    provider = FakeProvider(error=TranslationUnavailable())
    use_case = TranslateText(provider=provider, events=FakeRecorder())

    with pytest.raises(TranslationUnavailable):
        await use_case.execute(
            user_id=uuid4(),
            text="Hello",
            source_language="en",
            target_language="tr",
        )


@pytest.mark.parametrize(
    "result",
    [
        provider_result(source_language="xx"),
        provider_result(source_language="fr"),
        provider_result(translation=" "),
        provider_result(translation="x" * (MAX_TRANSLATED_CHARACTERS + 1)),
    ],
)
async def test_invalid_provider_output_is_rejected(
    result: ProviderTranslation,
) -> None:
    provider = FakeProvider(result=result)
    recorder = FakeRecorder()
    use_case = TranslateText(provider=provider, events=recorder)

    with pytest.raises(TranslationResponseInvalid):
        await use_case.execute(
            user_id=uuid4(),
            text="Hello",
            source_language="en",
            target_language="tr",
        )

    assert recorder.events[0].error_code == "TRANSLATION_RESPONSE_INVALID"


async def test_auto_detected_target_returns_a_same_language_result() -> None:
    provider = FakeProvider(
        result=provider_result(translation="Hello", source_language="en")
    )
    use_case = TranslateText(provider=provider, events=FakeRecorder())

    result = await use_case.execute(
        user_id=uuid4(),
        text="Hello",
        source_language="auto",
        target_language="en",
    )

    assert result.source_language == LanguageCode("en")
    assert result.target_language == LanguageCode("en")
    assert result.translation.value == "Hello"


@pytest.mark.parametrize(
    ("text", "source_language", "target_language", "error"),
    [
        ("   ", "en", "tr", InvalidTranslationText),
        ("Hello", "xx", "tr", UnsupportedLanguage),
        ("Hello", "en", "xx", UnsupportedLanguage),
        ("Hello", "en", "en", SourceEqualsTarget),
    ],
)
async def test_request_validation_happens_before_provider_call(
    text: str,
    source_language: str,
    target_language: str,
    error: type[Exception],
) -> None:
    provider = FakeProvider(result=provider_result())
    recorder = FakeRecorder()
    use_case = TranslateText(provider=provider, events=recorder)

    with pytest.raises(error):
        await use_case.execute(
            user_id=uuid4(),
            text=text,
            source_language=source_language,
            target_language=target_language,
        )

    assert provider.calls == []
    assert recorder.events == []


async def test_metadata_recorder_failure_does_not_fail_translation() -> None:
    use_case = TranslateText(
        provider=FakeProvider(result=provider_result()),
        events=FakeRecorder(fail=True),
    )

    result = await use_case.execute(
        user_id=uuid4(),
        text="Hello",
        source_language="en",
        target_language="tr",
    )

    assert result.translation.value == "Merhaba"
