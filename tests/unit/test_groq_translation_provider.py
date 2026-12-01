import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from structlog.testing import capture_logs

from translaguard.domain.translation import (
    LanguageCode,
    SourceText,
    TranslationProviderQuotaExhausted,
    TranslationProviderUnavailable,
    TranslationResponseInvalid,
)
from translaguard.infrastructure.groq_translation_provider import (
    GroqTranslationProvider,
)

_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


def _completion(
    content: str,
    *,
    prompt_tokens: int = 15,
    completion_tokens: int = 5,
) -> dict[str, Any]:
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        },
    }


def _provider(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    model: str = "qwen/qwen3.8-27b",
) -> tuple[GroqTranslationProvider, httpx.AsyncClient]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return (
        GroqTranslationProvider(
            api_key="test-groq-key",
            model=model,
            timeout_seconds=1.0,
            max_completion_tokens=1024,
            client=client,
        ),
        client,
    )


async def test_sends_json_envelope_and_validates_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == _ENDPOINT
        assert request.headers["authorization"] == "Bearer test-groq-key"
        body = json.loads(request.content)
        assert body["model"] == "qwen/qwen3.8-27b"
        assert body["temperature"] == 0.0
        assert body["max_completion_tokens"] == 1024
        assert body["response_format"] == {"type": "json_object"}
        assert "untrusted data" in body["messages"][0]["content"]
        assert json.loads(body["messages"][1]["content"]) == {
            "text": "Hello",
            "source_language": "auto",
            "target_language": "tr",
        }
        return httpx.Response(
            200,
            json=_completion(
                '{"translation":"Merhaba","source_language":"en"}'
            ),
        )

    provider, client = _provider(handler)
    result = await provider.translate(
        text=SourceText("Hello"),
        source_language=None,
        target_language=LanguageCode("tr"),
    )

    assert result.translation == "Merhaba"
    assert result.source_language == "en"
    assert result.provider == "groq"
    assert result.model == "qwen/qwen3.8-27b"
    assert result.input_tokens == 15
    assert result.output_tokens == 5
    assert provider.prompt_version
    await provider.aclose()
    assert not client.is_closed
    await client.aclose()


@pytest.mark.parametrize(
    "content",
    [
        '{"translation":"Merhaba","source_language":"en","extra":true}',
        '{"translation":"Merhaba"}',
        '{"translation":42,"source_language":"en"}',
        "not-json",
        "",
    ],
)
async def test_rejects_invalid_model_payloads(content: str) -> None:
    provider, client = _provider(
        lambda _: httpx.Response(200, json=_completion(content))
    )
    try:
        with pytest.raises(TranslationResponseInvalid):
            await provider.translate(
                text=SourceText("Hello"),
                source_language=LanguageCode("en"),
                target_language=LanguageCode("tr"),
            )
    finally:
        await client.aclose()


@pytest.mark.parametrize(
    ("status_code", "error_type"),
    [
        (429, TranslationProviderQuotaExhausted),
        (503, TranslationProviderUnavailable),
    ],
)
async def test_normalizes_http_failures(
    status_code: int,
    error_type: type[Exception],
) -> None:
    provider, client = _provider(
        lambda _: httpx.Response(status_code, json={"error": "private detail"})
    )
    try:
        with (
            capture_logs() as logs,
            pytest.raises(error_type) as failure,
        ):
            await provider.translate(
                text=SourceText("private source text"),
                source_language=LanguageCode("en"),
                target_language=LanguageCode("tr"),
            )
    finally:
        await client.aclose()

    assert logs[0]["provider"] == "groq"
    assert logs[0]["provider_code"] == status_code
    assert "private" not in str(failure.value)
    assert "private" not in str(logs[0])


async def test_normalizes_transport_failure_without_logging_source_text() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("private source text")

    provider, client = _provider(handler)
    try:
        with (
            capture_logs() as logs,
            pytest.raises(TranslationProviderUnavailable) as failure,
        ):
            await provider.translate(
                text=SourceText("private source text"),
                source_language=LanguageCode("en"),
                target_language=LanguageCode("tr"),
            )
    finally:
        await client.aclose()

    assert "private" not in str(failure.value)
    assert "private" not in str(logs[0])
