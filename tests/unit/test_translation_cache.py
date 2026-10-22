import base64
import json
import os
from collections.abc import AsyncIterator

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fakeredis.aioredis import FakeRedis

from translaguard.domain.translation import (
    CachedTranslation,
    LanguageCode,
    SourceText,
)
from translaguard.infrastructure.translation_cache import (
    HMACTranslationCacheKeyFactory,
    RedisEncryptedTranslationCache,
)

HMAC_KEY = b"h" * 32
ENCRYPTION_KEY = b"e" * 32


def key_factory() -> HMACTranslationCacheKeyFactory:
    return HMACTranslationCacheKeyFactory(HMAC_KEY)


def cache_key(factory: HMACTranslationCacheKeyFactory, text: str = "Hello") -> str:
    return factory.create(
        text=SourceText(text),
        source_language="auto",
        target_language=LanguageCode("tr"),
        provider="gemini",
        model="gemini-3.8-flash",
        prompt_version="translation-json-v1",
    )


def cached_value() -> CachedTranslation:
    return CachedTranslation(
        translation="Merhaba",
        source_language="en",
        provider="gemini",
        model="gemini-3.8-flash",
    )


@pytest.fixture
async def redis() -> AsyncIterator[FakeRedis]:
    client = FakeRedis(decode_responses=True)
    try:
        yield client
    finally:
        await client.aclose()


def test_hmac_key_is_deterministic_and_contains_no_source_text() -> None:
    factory = key_factory()

    first = cache_key(factory)
    second = cache_key(factory)
    other = cache_key(factory, "Hello!")

    assert first == second
    assert first != other
    assert first.startswith("translation:cache:v1:")
    assert "Hello" not in first
    assert len(first.removeprefix("translation:cache:v1:")) == 64


def test_cache_key_changes_with_contract_inputs() -> None:
    factory = key_factory()
    base = cache_key(factory)

    assert base != factory.create(
        text=SourceText("Hello"),
        source_language="en",
        target_language=LanguageCode("tr"),
        provider="gemini",
        model="gemini-3.8-flash",
        prompt_version="translation-json-v1",
    )
    assert base != factory.create(
        text=SourceText("Hello"),
        source_language="auto",
        target_language=LanguageCode("de"),
        provider="gemini",
        model="gemini-3.8-flash",
        prompt_version="translation-json-v1",
    )
    assert base != factory.create(
        text=SourceText("Hello"),
        source_language="auto",
        target_language=LanguageCode("tr"),
        provider="gemini",
        model="gemini-2.5-flash",
        prompt_version="translation-json-v1",
    )


async def test_encrypted_cache_round_trip_has_no_plaintext(redis: FakeRedis) -> None:
    factory = key_factory()
    key = cache_key(factory)
    cache = RedisEncryptedTranslationCache(redis, ENCRYPTION_KEY)
    value = cached_value()

    await cache.put(key, value, ttl_seconds=60)

    raw = await redis.get(key)
    assert isinstance(raw, str)
    assert "Hello" not in raw
    assert "Merhaba" not in raw
    assert await cache.get(key) == value
    ttl = await redis.ttl(key)
    assert 0 < ttl <= 60


async def test_tampered_cache_value_is_a_miss(redis: FakeRedis) -> None:
    key = cache_key(key_factory())
    cache = RedisEncryptedTranslationCache(redis, ENCRYPTION_KEY)
    await cache.put(key, cached_value(), ttl_seconds=60)
    raw = await redis.get(key)
    assert isinstance(raw, str)
    envelope = bytearray(base64.b64decode(raw))
    envelope[-1] ^= 0x01
    await redis.set(
        key,
        base64.b64encode(envelope).decode("ascii"),
        ex=60,
    )

    assert await cache.get(key) is None
    assert await redis.exists(key) == 0


async def test_cache_with_a_different_key_cannot_decrypt(redis: FakeRedis) -> None:
    key = cache_key(key_factory())
    await RedisEncryptedTranslationCache(redis, ENCRYPTION_KEY).put(
        key,
        cached_value(),
        ttl_seconds=60,
    )

    other_cache = RedisEncryptedTranslationCache(redis, b"x" * 32)

    assert await other_cache.get(key) is None


async def test_cache_rejects_extra_json_fields(redis: FakeRedis) -> None:
    key = cache_key(key_factory())
    payload = json.dumps(
        {
            "translation": "Merhaba",
            "source_language": "en",
            "provider": "gemini",
            "model": "gemini-3.8-flash",
            "unexpected": "value",
        },
        separators=(",", ":"),
    ).encode("utf-8")
    nonce = os.urandom(12)
    ciphertext = AESGCM(ENCRYPTION_KEY).encrypt(
        nonce,
        payload,
        key.encode("ascii"),
    )
    await redis.set(
        key,
        base64.b64encode(nonce + ciphertext).decode("ascii"),
        ex=60,
    )

    cache = RedisEncryptedTranslationCache(redis, ENCRYPTION_KEY)

    assert await cache.get(key) is None
