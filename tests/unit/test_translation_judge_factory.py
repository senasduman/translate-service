import base64
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from translaguard.infrastructure.ollaya_translation_judge import (
    OllayaTranslationJudge,
)
from translaguard.infrastructure.settings import Settings
from translaguard.infrastructure.translation_judge_factory import (
    build_translation_judge,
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
