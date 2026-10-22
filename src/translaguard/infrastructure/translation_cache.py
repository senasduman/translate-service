"""HMAC cache keys and AES-GCM encrypted Redis translation values."""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import json
import os

import structlog
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from redis.asyncio import Redis
from redis.exceptions import RedisError

from translaguard.domain.translation import (
    CACHE_KEY_VERSION,
    CachedTranslation,
    LanguageCode,
    SourceText,
)

logger = structlog.get_logger(__name__)

_CACHE_KEY_PREFIX = "translation:cache:v1:"
_OPERATION_TIMEOUT_SECONDS = 3.0
_NONCE_BYTES = 12
_PAYLOAD_FIELDS = frozenset(
    {"translation", "source_language", "provider", "model"}
)


class HMACTranslationCacheKeyFactory:
    """Create opaque, deterministic cache keys without storing source text."""

    def __init__(self, secret: bytes) -> None:
        if len(secret) != 32:
            raise ValueError("cache HMAC key must be 32 bytes")
        self._secret = secret

    def create(
        self,
        *,
        text: SourceText,
        source_language: str,
        target_language: LanguageCode,
        provider: str,
        model: str,
        prompt_version: str,
    ) -> str:
        payload = json.dumps(
            {
                "key_version": CACHE_KEY_VERSION,
                "text": text.value,
                "source_language": source_language,
                "target_language": target_language.value,
                "provider": provider,
                "model": model,
                "prompt_version": prompt_version,
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        digest = hmac.new(self._secret, payload, hashlib.sha256).hexdigest()
        return _CACHE_KEY_PREFIX + digest


class RedisEncryptedTranslationCache:
    """Store only authenticated encrypted payloads in Redis."""

    def __init__(self, redis: Redis, encryption_key: bytes) -> None:
        if len(encryption_key) != 32:
            raise ValueError("cache encryption key must be 32 bytes")
        self._redis = redis
        self._aes = AESGCM(encryption_key)

    async def get(self, key: str) -> CachedTranslation | None:
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS):
                raw = await self._redis.get(key)
            if raw is None:
                return None
            encoded = raw.encode("ascii") if isinstance(raw, str) else raw
            envelope = base64.b64decode(encoded, validate=True)
            if len(envelope) <= _NONCE_BYTES:
                raise ValueError("cache envelope is too short")
            nonce = envelope[:_NONCE_BYTES]
            ciphertext = envelope[_NONCE_BYTES:]
            plaintext = self._aes.decrypt(
                nonce,
                ciphertext,
                key.encode("ascii"),
            )
            data = json.loads(plaintext)
            if not isinstance(data, dict) or set(data) != _PAYLOAD_FIELDS:
                return None
            return CachedTranslation(
                translation=data["translation"],
                source_language=data["source_language"],
                provider=data["provider"],
                model=data["model"],
            )
        except (
            InvalidTag,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
            binascii.Error,
            UnicodeError,
        ) as error:
            logger.warning(
                "translation_cache_integrity_failed",
                error_type=type(error).__name__,
            )
            await self._delete_corrupt(key)
            return None
        except (RedisError, OSError, TimeoutError) as error:
            logger.warning(
                "translation_cache_read_failed",
                error_type=type(error).__name__,
            )
            return None

    async def _delete_corrupt(self, key: str) -> None:
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS):
                await self._redis.delete(key)
        except (RedisError, OSError, TimeoutError) as error:
            logger.warning(
                "translation_cache_delete_failed",
                error_type=type(error).__name__,
            )

    async def put(
        self,
        key: str,
        value: CachedTranslation,
        *,
        ttl_seconds: int,
    ) -> None:
        if ttl_seconds < 1:
            raise ValueError("cache TTL must be positive")
        payload = json.dumps(
            {
                "translation": value.translation,
                "source_language": value.source_language,
                "provider": value.provider,
                "model": value.model,
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        nonce = os.urandom(_NONCE_BYTES)
        ciphertext = self._aes.encrypt(
            nonce,
            payload,
            key.encode("ascii"),
        )
        encoded = base64.b64encode(nonce + ciphertext).decode("ascii")
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS):
                await self._redis.set(key, encoded, ex=ttl_seconds)
        except (RedisError, OSError, TimeoutError) as error:
            logger.warning(
                "translation_cache_write_failed",
                error_type=type(error).__name__,
            )

    async def delete(self, key: str) -> None:
        try:
            async with asyncio.timeout(_OPERATION_TIMEOUT_SECONDS):
                await self._redis.delete(key)
        except (RedisError, OSError, TimeoutError) as error:
            logger.warning(
                "translation_cache_delete_failed",
                error_type=type(error).__name__,
            )
