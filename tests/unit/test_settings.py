from typing import Any

import pytest
from pydantic import ValidationError

from translaguard.infrastructure.settings import DecisionMode, Settings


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
        decision_api_key="decision-secret-value",
    )

    representation = repr(settings)

    assert "gemini-secret-value" not in representation
    assert "decision-secret-value" not in representation


def test_requires_gemini_key_when_gemini_is_enabled() -> None:
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        build_settings(gemini_enabled=True)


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
