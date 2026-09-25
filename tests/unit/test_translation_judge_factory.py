from typing import Any

import pytest

from translaguard.infrastructure.ollaya_translation_judge import (
    OllayaTranslationJudge,
)
from translaguard.infrastructure.settings import Settings
from translaguard.infrastructure.translation_judge_factory import (
    build_translation_judge,
)


def build_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "postgresql+asyncpg://user:password@localhost/db",
        "redis_url": "redis://localhost:6379/0",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


def test_disabled_backend_builds_no_judge() -> None:
    assert build_translation_judge(build_settings()) is None


@pytest.mark.asyncio
async def test_enabled_decisions_use_ollaya_defaults() -> None:
    judge = build_translation_judge(
        build_settings(
            decision_enabled=True,
            decision_base_url="http://127.0.0.1:11435",
            decision_api_key="local-secret",
        )
    )

    assert isinstance(judge, OllayaTranslationJudge)
    assert judge.model == "laya"
    await judge.aclose()
