"""Validated application configuration loaded from the environment."""

import base64
import binascii
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self

from pydantic import AnyHttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class RuntimeEnvironment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class DecisionMode(StrEnum):
    SHADOW = "shadow"
    ENFORCE = "enforce"


TranslationProviderName = Literal["disabled", "gemini", "groq"]


class Settings(BaseSettings):
    """Immutable and validated server-side configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        case_sensitive=False,
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

    app_name: str = "TranslaGuard"
    environment: RuntimeEnvironment = RuntimeEnvironment.DEVELOPMENT
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    web_dist_path: Path | None = None

    database_url: SecretStr
    redis_url: SecretStr
    cache_hmac_key: SecretStr
    cache_encryption_key: SecretStr

    jwt_private_key: SecretStr
    jwt_public_key: SecretStr
    jwt_issuer: str = "translaguard"
    jwt_audience: str = "translaguard-clients"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 2_592_000
    jwt_leeway_seconds: int = 5

    refresh_cookie_name: str = "translaguard_refresh"
    refresh_cookie_secure: bool = True

    turnstile_enabled: bool = True
    turnstile_secret_key: SecretStr | None = None
    turnstile_verify_url: AnyHttpUrl = AnyHttpUrl(
        "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    )
    turnstile_expected_hostname: str | None = None
    turnstile_expected_action: str = "register"
    turnstile_max_age_seconds: int = 300

    gemini_enabled: bool = False
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_timeout_seconds: float = 60.0
    gemini_max_output_tokens: int = 8_192
    translation_provider: TranslationProviderName | None = None
    groq_api_key: SecretStr | None = None
    groq_model: str = "qwen/qwen3.8-27b"
    groq_timeout_seconds: float = 60.0
    groq_max_completion_tokens: int = 8_192

    translation_cache_ttl_seconds: int = 86_400
    translation_lock_ttl_seconds: int = 240
    translation_lock_wait_seconds: float = 30.0
    translation_retry_max_attempts: int = 3
    translation_retry_base_seconds: float = 0.25
    translation_retry_max_seconds: float = 2.0
    translation_user_requests_per_minute: int = 30
    translation_user_provider_attempts_per_day: int = 100
    translation_global_provider_attempts_per_minute: int = 30
    translation_global_provider_attempts_per_day: int = 500
    translation_event_timeout_seconds: float = 2.0

    decision_enabled: bool = False
    decision_mode: DecisionMode = DecisionMode.SHADOW
    decision_base_url: AnyHttpUrl | None = None
    decision_api_key: SecretStr | None = None
    decision_model: str = "laya"

    @model_validator(mode="after")
    def validate_provider_credentials(self) -> Self:
        if self._secret_is_missing(self.jwt_private_key):
            raise ValueError("JWT_PRIVATE_KEY must not be empty")
        if self._secret_is_missing(self.jwt_public_key):
            raise ValueError("JWT_PUBLIC_KEY must not be empty")
        if not self.jwt_issuer.strip():
            raise ValueError("JWT_ISSUER must not be empty")
        if not self.jwt_audience.strip():
            raise ValueError("JWT_AUDIENCE must not be empty")
        if self.access_token_ttl_seconds <= 0:
            raise ValueError("ACCESS_TOKEN_TTL_SECONDS must be positive")
        if self.refresh_token_ttl_seconds <= 0:
            raise ValueError("REFRESH_TOKEN_TTL_SECONDS must be positive")
        if self.jwt_leeway_seconds < 0:
            raise ValueError("JWT_LEEWAY_SECONDS must not be negative")
        if not self.refresh_cookie_name.strip():
            raise ValueError("REFRESH_COOKIE_NAME must not be empty")
        if self.turnstile_max_age_seconds <= 0:
            raise ValueError("TURNSTILE_MAX_AGE_SECONDS must be positive")
        if not self.turnstile_expected_action.strip():
            raise ValueError("TURNSTILE_EXPECTED_ACTION must not be empty")

        if self.turnstile_enabled and self._secret_is_missing(
            self.turnstile_secret_key
        ):
            raise ValueError(
                "TURNSTILE_SECRET_KEY is required when TURNSTILE_ENABLED is true"
            )

        if self.environment == RuntimeEnvironment.PRODUCTION:
            if not self.turnstile_enabled:
                raise ValueError("TURNSTILE_ENABLED must be true in production")
            if not self.refresh_cookie_secure:
                raise ValueError("REFRESH_COOKIE_SECURE must be true in production")
            if not self.turnstile_expected_hostname:
                raise ValueError(
                    "TURNSTILE_EXPECTED_HOSTNAME is required in production"
                )

        hmac_key = self._decode_cache_key(
            self.cache_hmac_key, "CACHE_HMAC_KEY"
        )
        encryption_key = self._decode_cache_key(
            self.cache_encryption_key, "CACHE_ENCRYPTION_KEY"
        )
        if hmac_key == encryption_key:
            raise ValueError("CACHE_HMAC_KEY and CACHE_ENCRYPTION_KEY must differ")

        if self.translation_cache_ttl_seconds < 1:
            raise ValueError("TRANSLATION_CACHE_TTL_SECONDS must be positive")
        if self.translation_lock_ttl_seconds < 1:
            raise ValueError("TRANSLATION_LOCK_TTL_SECONDS must be positive")
        if not 0 <= self.translation_lock_wait_seconds <= self.translation_lock_ttl_seconds:
            raise ValueError(
                "TRANSLATION_LOCK_WAIT_SECONDS must be between 0 and "
                "TRANSLATION_LOCK_TTL_SECONDS"
            )
        if not 1 <= self.translation_retry_max_attempts <= 5:
            raise ValueError("TRANSLATION_RETRY_MAX_ATTEMPTS must be between 1 and 5")
        if self.translation_retry_base_seconds < 0:
            raise ValueError("TRANSLATION_RETRY_BASE_SECONDS must not be negative")
        if self.translation_retry_max_seconds < self.translation_retry_base_seconds:
            raise ValueError(
                "TRANSLATION_RETRY_MAX_SECONDS must not be less than "
                "TRANSLATION_RETRY_BASE_SECONDS"
            )
        for value, name in (
            (
                self.translation_user_requests_per_minute,
                "TRANSLATION_USER_REQUESTS_PER_MINUTE",
            ),
            (
                self.translation_user_provider_attempts_per_day,
                "TRANSLATION_USER_PROVIDER_ATTEMPTS_PER_DAY",
            ),
            (
                self.translation_global_provider_attempts_per_minute,
                "TRANSLATION_GLOBAL_PROVIDER_ATTEMPTS_PER_MINUTE",
            ),
            (
                self.translation_global_provider_attempts_per_day,
                "TRANSLATION_GLOBAL_PROVIDER_ATTEMPTS_PER_DAY",
            ),
        ):
            if value < 1:
                raise ValueError(f"{name} must be positive")
        if not 0 < self.translation_event_timeout_seconds <= 30:
            raise ValueError(
                "TRANSLATION_EVENT_TIMEOUT_SECONDS must be greater than 0 and at most 30"
            )

        if not self.gemini_model.strip():
            raise ValueError("GEMINI_MODEL must not be empty")
        if not 0 < self.gemini_timeout_seconds <= 120:
            raise ValueError(
                "GEMINI_TIMEOUT_SECONDS must be greater than 0 and at most 120"
            )
        if not 1 <= self.gemini_max_output_tokens <= 65_536:
            raise ValueError(
                "GEMINI_MAX_OUTPUT_TOKENS must be between 1 and 65536"
            )
        provider = self.selected_translation_provider
        if provider == "gemini" and self._secret_is_missing(self.gemini_api_key):
            raise ValueError("GEMINI_API_KEY is required when GEMINI_ENABLED is true")
        if not self.groq_model.strip():
            raise ValueError("GROQ_MODEL must not be empty")
        if not 0 < self.groq_timeout_seconds <= 120:
            raise ValueError(
                "GROQ_TIMEOUT_SECONDS must be greater than 0 and at most 120"
            )
        if not 1 <= self.groq_max_completion_tokens <= 65_536:
            raise ValueError(
                "GROQ_MAX_COMPLETION_TOKENS must be between 1 and 65536"
            )
        if provider == "groq" and self._secret_is_missing(self.groq_api_key):
            raise ValueError("GROQ_API_KEY is required when TRANSLATION_PROVIDER=groq")

        if self.decision_enabled and self._secret_is_missing(self.decision_api_key):
            raise ValueError(
                "DECISION_API_KEY is required when DECISION_ENABLED is true"
            )

        if self.decision_enabled and self.decision_base_url is None:
            raise ValueError(
                "DECISION_BASE_URL is required when DECISION_ENABLED is true"
            )

        if not self.decision_model.strip():
            raise ValueError("DECISION_MODEL must not be empty")

        return self

    @property
    def selected_translation_provider(self) -> TranslationProviderName:
        """Resolve an explicit provider or preserve legacy Gemini configuration."""

        if self.translation_provider is not None:
            return self.translation_provider
        return "gemini" if self.gemini_enabled else "disabled"

    @property
    def cache_hmac_key_bytes(self) -> bytes:
        return self._decode_cache_key(self.cache_hmac_key, "CACHE_HMAC_KEY")

    @property
    def cache_encryption_key_bytes(self) -> bytes:
        return self._decode_cache_key(
            self.cache_encryption_key,
            "CACHE_ENCRYPTION_KEY",
        )

    @staticmethod
    def _decode_cache_key(secret: SecretStr, name: str) -> bytes:
        value = secret.get_secret_value().strip()
        try:
            decoded = base64.b64decode(
                value.encode("ascii"),
                altchars=b"-_",
                validate=True,
            )
        except (ValueError, UnicodeEncodeError, binascii.Error) as exc:
            raise ValueError(f"{name} must be URL-safe base64") from exc
        if len(decoded) != 32:
            raise ValueError(f"{name} must decode to exactly 32 bytes")
        return decoded

    @staticmethod
    def _secret_is_missing(secret: SecretStr | None) -> bool:
        return secret is None or not secret.get_secret_value().strip()
