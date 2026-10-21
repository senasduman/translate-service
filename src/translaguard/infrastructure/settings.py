"""Validated application configuration loaded from the environment."""

from enum import StrEnum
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

    database_url: SecretStr
    redis_url: SecretStr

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
        if self.gemini_enabled and self._secret_is_missing(self.gemini_api_key):
            raise ValueError("GEMINI_API_KEY is required when GEMINI_ENABLED is true")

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

    @staticmethod
    def _secret_is_missing(secret: SecretStr | None) -> bool:
        return secret is None or not secret.get_secret_value().strip()
