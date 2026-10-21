"""Argon2id password hashing with bounded concurrency."""

from __future__ import annotations

import asyncio
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


class Argon2PasswordHasher:
    """Hash and verify passwords off the event loop.

    Parameters follow the documented 19 MiB, two-iteration profile. A semaphore
    limits concurrent memory-expensive operations per process.
    """

    def __init__(self, *, max_concurrency: int = 2) -> None:
        self._hasher = PasswordHasher(
            time_cost=2,
            memory_cost=19_456,
            parallelism=1,
            hash_len=32,
            salt_len=16,
        )
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._dummy_hash = self._hasher.hash(secrets.token_urlsafe(32))

    async def hash(self, password: str) -> str:
        async with self._semaphore:
            return await asyncio.to_thread(self._hasher.hash, password)

    async def verify(self, password: str, password_hash: str) -> bool:
        try:
            async with self._semaphore:
                return await asyncio.to_thread(
                    self._hasher.verify,
                    password_hash,
                    password,
                )
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    async def verify_dummy(self, password: str) -> None:
        await self.verify(password, self._dummy_hash)
