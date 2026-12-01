import base64
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import ValidationError

from translaguard.infrastructure.settings import (
    DecisionMode,
    RuntimeEnvironment,
    Settings,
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


def settings_from_values(values: dict[str, Any]) -> Settings:
    # BaseSettings accepts this runtime-only argument, but mypy omits it from
    # the generated constructor signature. It prevents a developer's .env
    # file from influencing deterministic unit tests.
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


def build_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": (
            "postgresql+asyncpg://translaguard:local-password"
            "@localhost:5432/translaguard"
        ),
        "redis_url": "redis://localhost:6379/0",
        "cache_hmac_key": TEST_CACHE_HMAC_KEY,
        "cache_encryption_key": TEST_CACHE_ENCRYPTION_KEY,
        "jwt_private_key": TEST_PRIVATE_KEY,
        "jwt_public_key": TEST_PUBLIC_KEY,
        "turnstile_enabled": False,
    }
    values.update(overrides)
    return settings_from_values(values)


def test_requires_database_and_redis_urls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)

    with pytest.raises(ValidationError):
        settings_from_values({})


def test_hides_secrets_in_representation() -> None:
    settings = build_settings(
        gemini_api_key="gemini-secret-value",
        groq_api_key="groq-secret-value",
        decision_api_key="decision-secret-value",
        turnstile_secret_key="turnstile-secret-value",
    )

    representation = repr(settings)

    assert "gemini-secret-value" not in representation
    assert "groq-secret-value" not in representation
    assert "decision-secret-value" not in representation
    assert "turnstile-secret-value" not in representation
    assert TEST_CACHE_HMAC_KEY not in representation
    assert TEST_CACHE_ENCRYPTION_KEY not in representation
    assert "BEGIN PRIVATE KEY" not in representation


def test_requires_both_cache_keys() -> None:
    with pytest.raises(ValidationError, match="cache_hmac_key"):
        settings_from_values(
            {
                "database_url": (
                    "postgresql+asyncpg://translaguard:local-password"
                    "@localhost:5432/translaguard"
                ),
                "redis_url": "redis://localhost:6379/0",
                "cache_encryption_key": TEST_CACHE_ENCRYPTION_KEY,
                "jwt_private_key": TEST_PRIVATE_KEY,
                "jwt_public_key": TEST_PUBLIC_KEY,
                "turnstile_enabled": False,
            }
        )


def test_requires_turnstile_secret_when_enabled() -> None:
    with pytest.raises(ValidationError, match="TURNSTILE_SECRET_KEY"):
        build_settings(turnstile_enabled=True)


def test_production_requires_turnstile_and_secure_cookie() -> None:
    with pytest.raises(ValidationError, match="TURNSTILE_ENABLED"):
        build_settings(environment=RuntimeEnvironment.PRODUCTION)

    with pytest.raises(ValidationError, match="REFRESH_COOKIE_SECURE"):
        build_settings(
            environment=RuntimeEnvironment.PRODUCTION,
            turnstile_enabled=True,
            turnstile_secret_key="turnstile-secret",
            turnstile_expected_hostname="translaguard.example",
            refresh_cookie_secure=False,
        )


def test_production_requires_expected_turnstile_hostname() -> None:
    with pytest.raises(ValidationError, match="TURNSTILE_EXPECTED_HOSTNAME"):
        build_settings(
            environment=RuntimeEnvironment.PRODUCTION,
            turnstile_enabled=True,
            turnstile_secret_key="turnstile-secret",
        )


def test_rejects_non_positive_token_lifetimes() -> None:
    with pytest.raises(ValidationError, match="ACCESS_TOKEN_TTL_SECONDS"):
        build_settings(access_token_ttl_seconds=0)

    with pytest.raises(ValidationError, match="REFRESH_TOKEN_TTL_SECONDS"):
        build_settings(refresh_token_ttl_seconds=0)

    with pytest.raises(ValidationError, match="TURNSTILE_MAX_AGE_SECONDS"):
        build_settings(turnstile_max_age_seconds=0)

    with pytest.raises(ValidationError, match="TURNSTILE_EXPECTED_ACTION"):
        build_settings(turnstile_expected_action=" ")


def test_requires_gemini_key_when_gemini_is_enabled() -> None:
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        build_settings(gemini_enabled=True)


def test_requires_groq_key_when_groq_is_selected() -> None:
    with pytest.raises(ValidationError, match="GROQ_API_KEY"):
        build_settings(translation_provider="groq")


def test_rejects_invalid_gemini_limits() -> None:
    with pytest.raises(ValidationError, match="GEMINI_MODEL"):
        build_settings(gemini_model=" ")

    with pytest.raises(ValidationError, match="GEMINI_TIMEOUT_SECONDS"):
        build_settings(gemini_timeout_seconds=0)

    with pytest.raises(ValidationError, match="GEMINI_MAX_OUTPUT_TOKENS"):
        build_settings(gemini_max_output_tokens=0)


def test_rejects_invalid_groq_limits() -> None:
    with pytest.raises(ValidationError, match="GROQ_MODEL"):
        build_settings(groq_model=" ")

    with pytest.raises(ValidationError, match="GROQ_TIMEOUT_SECONDS"):
        build_settings(groq_timeout_seconds=0)

    with pytest.raises(ValidationError, match="GROQ_MAX_COMPLETION_TOKENS"):
        build_settings(groq_max_completion_tokens=0)


def test_rejects_invalid_cache_keys() -> None:
    with pytest.raises(ValidationError, match="CACHE_HMAC_KEY"):
        build_settings(cache_hmac_key="not-base64")

    with pytest.raises(ValidationError, match="32 bytes"):
        build_settings(
            cache_hmac_key=base64.urlsafe_b64encode(b"short").decode("ascii")
        )

    with pytest.raises(ValidationError, match="must differ"):
        build_settings(cache_encryption_key=TEST_CACHE_HMAC_KEY)


def test_rejects_invalid_translation_resilience_limits() -> None:
    with pytest.raises(ValidationError, match="TRANSLATION_RETRY_MAX_ATTEMPTS"):
        build_settings(translation_retry_max_attempts=0)

    with pytest.raises(ValidationError, match="TRANSLATION_LOCK_WAIT_SECONDS"):
        build_settings(translation_lock_wait_seconds=999)

    with pytest.raises(ValidationError, match="TRANSLATION_EVENT_TIMEOUT_SECONDS"):
        build_settings(translation_event_timeout_seconds=0)


def test_requires_decision_key_when_decisions_are_enabled() -> None:
    with pytest.raises(ValidationError, match="DECISION_API_KEY"):
        build_settings(
            decision_enabled=True,
            decision_base_url="http://127.0.0.1:11435",
        )


def test_requires_base_url_for_ollaya() -> None:
    with pytest.raises(ValidationError, match="DECISION_BASE_URL"):
        build_settings(
            decision_enabled=True,
            decision_api_key="local-secret",
        )


def test_accepts_shadow_ollaya_configuration() -> None:
    settings = build_settings(
        decision_enabled=True,
        decision_mode=DecisionMode.SHADOW,
        decision_base_url="http://127.0.0.1:11435",
        decision_api_key="local-secret",
        decision_model="laya",
    )

    assert settings.decision_enabled is True
    assert settings.decision_mode is DecisionMode.SHADOW
    assert str(settings.decision_base_url) == "http://127.0.0.1:11435/"
