import base64
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from translaguard.infrastructure.gemini_translation_provider import (
    DisabledTranslationProvider,
    GeminiTranslationProvider,
)
from translaguard.infrastructure.groq_translation_provider import (
    GroqTranslationProvider,
)
from translaguard.infrastructure.settings import Settings
from translaguard.infrastructure.translation_provider_factory import (
    build_translation_provider,
)


def _test_key_pair() -> tuple[str, str]:
    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return private_pem, public_pem


TEST_PRIVATE_KEY, TEST_PUBLIC_KEY = _test_key_pair()
TEST_CACHE_HMAC_KEY = base64.urlsafe_b64encode(b"h" * 32).decode("ascii")
TEST_CACHE_ENCRYPTION_KEY = base64.urlsafe_b64encode(b"e" * 32).decode("ascii")


def build_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "postgresql+asyncpg://user:password@localhost/db",
        "redis_url": "redis://localhost:6379/0",
        "cache_hmac_key": TEST_CACHE_HMAC_KEY,
        "cache_encryption_key": TEST_CACHE_ENCRYPTION_KEY,
        "jwt_private_key": TEST_PRIVATE_KEY,
        "jwt_public_key": TEST_PUBLIC_KEY,
        "turnstile_enabled": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


def test_disabled_gemini_builds_the_disabled_provider() -> None:
    provider = build_translation_provider(build_settings())

    assert isinstance(provider, DisabledTranslationProvider)


@pytest.mark.asyncio
async def test_enabled_gemini_builds_the_configured_adapter() -> None:
    provider = build_translation_provider(
        build_settings(
            gemini_enabled=True,
            gemini_api_key="test-key",
            gemini_model="gemini-test",
            gemini_timeout_seconds=3.5,
            gemini_max_output_tokens=1234,
        )
    )

    assert isinstance(provider, GeminiTranslationProvider)
    assert provider.provider == "gemini"
    assert provider.model == "gemini-test"
    await provider.aclose()


@pytest.mark.asyncio
async def test_selected_groq_builds_the_configured_adapter() -> None:
    provider = build_translation_provider(
        build_settings(
            translation_provider="groq",
            groq_api_key="test-key",
            groq_model="qwen-test",
            groq_timeout_seconds=3.5,
            groq_max_completion_tokens=1234,
        )
    )

    assert isinstance(provider, GroqTranslationProvider)
    assert provider.provider == "groq"
    assert provider.model == "qwen-test"
    await provider.aclose()
