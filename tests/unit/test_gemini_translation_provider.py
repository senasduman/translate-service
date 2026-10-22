import asyncio
import json
from types import SimpleNamespace
from typing import Any

import pytest
from structlog.testing import capture_logs

from translaguard.domain.translation import (
    LanguageCode,
    SourceText,
    TranslationProviderQuotaExhausted,
    TranslationProviderUnavailable,
    TranslationResponseInvalid,
)
from translaguard.infrastructure.gemini_translation_provider import (
    PROMPT_VERSION,
    GeminiTranslationProvider,
)


class FakeModels:
    def __init__(
        self,
        *,
        response: Any = None,
        error: Exception | None = None,
        delay_seconds: float = 0.0,
    ) -> None:
        self.response = response
        self.error = error
        self.delay_seconds = delay_seconds
        self.calls: list[dict[str, Any]] = []

    async def generate_content(
        self,
        *,
        model: str,
        contents: str,
        config: Any,
    ) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        if self.error is not None:
            raise self.error
        return self.response


class FakeAio:
    def __init__(self, models: FakeModels) -> None:
        self.models = models
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


class FakeClient:
    def __init__(self, models: FakeModels) -> None:
        self.aio = FakeAio(models)


def response(
    payload: str,
    *,
    prompt_tokens: int | None = 12,
    candidate_tokens: int | None = 4,
) -> SimpleNamespace:
    return SimpleNamespace(
        text=payload,
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=candidate_tokens,
        ),
    )


def build_provider(
    client: FakeClient,
    *,
    timeout_seconds: float = 1.0,
    max_output_tokens: int = 8_192,
) -> GeminiTranslationProvider:
    return GeminiTranslationProvider(
        api_key="test-key",
        model="gemini-3.8-flash",
        timeout_seconds=timeout_seconds,
        max_output_tokens=max_output_tokens,
        client=client,
    )


async def test_sends_fixed_json_envelope_and_validates_success() -> None:
    models = FakeModels(
        response=response(
            '{"translation":"Merhaba","source_language":"en"}'
        )
    )
    provider = build_provider(FakeClient(models))

    result = await provider.translate(
        text=SourceText("Hello"),
        source_language=None,
        target_language=LanguageCode("tr"),
    )

    assert result.translation == "Merhaba"
    assert result.source_language == "en"
    assert result.provider == "gemini"
    assert result.model == "gemini-3.8-flash"
    assert result.input_tokens == 12
    assert result.output_tokens == 4
    assert provider.prompt_version == PROMPT_VERSION

    call = models.calls[0]
    assert call["model"] == "gemini-3.8-flash"
    assert json.loads(call["contents"]) == {
        "text": "Hello",
        "source_language": "auto",
        "target_language": "tr",
    }
    config = call["config"]
    assert config.response_mime_type == "application/json"
    assert config.temperature == 0.0
    assert config.max_output_tokens == 8_192
    assert "untrusted data" in str(config.system_instruction)
    assert "Hello" not in str(config.system_instruction)
    assert config.response_json_schema["additionalProperties"] is False
    assert set(config.response_json_schema["required"]) == {
        "translation",
        "source_language",
    }


async def test_explicit_source_language_is_sent_in_envelope() -> None:
    models = FakeModels(
        response=response('{"translation":"Merhaba","source_language":"en"}')
    )
    provider = build_provider(FakeClient(models))

    await provider.translate(
        text=SourceText("Hello"),
        source_language=LanguageCode("en"),
        target_language=LanguageCode("tr"),
    )

    assert json.loads(models.calls[0]["contents"])["source_language"] == "en"


@pytest.mark.parametrize(
    "payload",
    [
        '{"translation":"Merhaba","source_language":"en","extra":true}',
        '{"translation":"Merhaba"}',
        '{"translation":42,"source_language":"en"}',
        "not-json",
        "",
    ],
)
async def test_rejects_malformed_or_extra_key_responses(payload: str) -> None:
    provider = build_provider(FakeClient(FakeModels(response=response(payload))))

    with pytest.raises(TranslationResponseInvalid):
        await provider.translate(
            text=SourceText("Hello"),
            source_language=LanguageCode("en"),
            target_language=LanguageCode("tr"),
        )


async def test_missing_response_text_is_invalid() -> None:
    provider = build_provider(FakeClient(FakeModels(response=response(None))))  # type: ignore[arg-type]

    with pytest.raises(TranslationResponseInvalid):
        await provider.translate(
            text=SourceText("Hello"),
            source_language=LanguageCode("en"),
            target_language=LanguageCode("tr"),
        )


async def test_provider_error_is_normalized_without_leaking_details() -> None:
    provider = build_provider(
        FakeClient(FakeModels(error=RuntimeError("secret source text")))
    )

    with (
        capture_logs() as logs,
        pytest.raises(TranslationProviderUnavailable) as failure,
    ):
        await provider.translate(
            text=SourceText("secret source text"),
            source_language=LanguageCode("en"),
            target_language=LanguageCode("tr"),
        )

    assert "secret source text" not in str(failure.value)
    assert logs[0]["event"] == "translation_provider_call_failed"
    assert logs[0]["error_type"] == "RuntimeError"
    assert "secret source text" not in str(logs[0])


async def test_provider_quota_error_is_not_reported_as_generic_failure() -> None:
    class QuotaError(Exception):
        code = 429

    provider = build_provider(FakeClient(FakeModels(error=QuotaError("quota"))))

    with (
        capture_logs() as logs,
        pytest.raises(TranslationProviderQuotaExhausted),
    ):
        await provider.translate(
            text=SourceText("Hello"),
            source_language=LanguageCode("en"),
            target_language=LanguageCode("tr"),
        )

    assert logs[0]["provider_code"] == 429


async def test_provider_timeout_is_normalized() -> None:
    provider = build_provider(
        FakeClient(FakeModels(response=response("{}"), delay_seconds=1.0)),
        timeout_seconds=0.01,
    )

    with pytest.raises(TranslationProviderUnavailable):
        await provider.translate(
            text=SourceText("Hello"),
            source_language=LanguageCode("en"),
            target_language=LanguageCode("tr"),
        )


async def test_invalid_usage_counts_become_none() -> None:
    provider = build_provider(
        FakeClient(
            FakeModels(
                response=response(
                    '{"translation":"Merhaba","source_language":"en"}',
                    prompt_tokens=None,
                    candidate_tokens=None,
                )
            )
        )
    )

    result = await provider.translate(
        text=SourceText("Hello"),
        source_language=LanguageCode("en"),
        target_language=LanguageCode("tr"),
    )

    assert result.input_tokens is None
    assert result.output_tokens is None


async def test_injected_client_is_not_closed() -> None:
    client = FakeClient(FakeModels())
    provider = build_provider(client)

    await provider.aclose()

    assert client.aio.closed is False
