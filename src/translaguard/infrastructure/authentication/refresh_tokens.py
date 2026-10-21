"""Opaque refresh-token generation and one-way hashing."""

from __future__ import annotations

import secrets

from translaguard.domain.authentication import RefreshToken, hash_refresh_token

_TOKEN_BYTES = 32


class SecretsRefreshTokenService:
    """Generate 256-bit tokens and store only their SHA-256 digests."""

    def generate(self) -> RefreshToken:
        raw_token = secrets.token_urlsafe(_TOKEN_BYTES)
        return RefreshToken(
            raw_token=raw_token,
            token_hash=hash_refresh_token(raw_token),
        )

    def hash(self, raw_token: str) -> str:
        return hash_refresh_token(raw_token)
