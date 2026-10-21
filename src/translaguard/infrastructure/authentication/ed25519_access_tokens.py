"""EdDSA access-token issuance and strict validation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from translaguard.domain.authentication import (
    AccessTokenClaims,
    AccessTokenInvalid,
    IssuedAccessToken,
)

_REQUIRED_CLAIMS = ("iss", "aud", "sub", "jti", "iat", "nbf", "exp", "typ")
_ALGORITHM = "EdDSA"


def _pem_bytes(value: str) -> bytes:
    return value.replace("\\n", "\n").strip().encode("utf-8")


class Ed25519AccessTokenService:
    """Sign and verify short-lived access tokens with a server-owned key."""

    def __init__(
        self,
        *,
        private_key_pem: str,
        public_key_pem: str,
        issuer: str,
        audience: str,
        ttl_seconds: int,
        leeway_seconds: int,
    ) -> None:
        try:
            private_key = serialization.load_pem_private_key(
                _pem_bytes(private_key_pem),
                password=None,
            )
            public_key = serialization.load_pem_public_key(_pem_bytes(public_key_pem))
        except (ValueError, TypeError) as exc:
            raise ValueError("JWT key configuration is invalid") from exc

        if not isinstance(private_key, Ed25519PrivateKey) or not isinstance(
            public_key, Ed25519PublicKey
        ):
            raise TypeError("JWT keys must use Ed25519")

        derived_public = private_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        configured_public = public_key.public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        if derived_public != configured_public:
            raise ValueError("JWT public key does not match the private key")

        self._private_key = private_key
        self._public_key = public_key
        self._issuer = issuer
        self._audience = audience
        self._ttl = ttl_seconds
        self._leeway = leeway_seconds

    def issue(self, *, user_id: UUID, now: datetime) -> IssuedAccessToken:
        jti = uuid4()
        expires_at = now + timedelta(seconds=self._ttl)
        timestamp = int(now.timestamp())
        claims: dict[str, Any] = {
            "iss": self._issuer,
            "aud": self._audience,
            "sub": str(user_id),
            "jti": str(jti),
            "iat": timestamp,
            "nbf": timestamp,
            "exp": int(expires_at.timestamp()),
            "typ": "access",
        }
        token = jwt.encode(claims, self._private_key, algorithm=_ALGORITHM)
        return IssuedAccessToken(
            token=token,
            jti=jti,
            issued_at=now,
            expires_at=expires_at,
        )

    def verify(self, token: str) -> AccessTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._public_key,
                algorithms=[_ALGORITHM],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": list(_REQUIRED_CLAIMS)},
            )
            if payload.get("typ") != "access":
                raise AccessTokenInvalid

            user_id = UUID(str(payload["sub"]))
            jti = UUID(str(payload["jti"]))
            issued_at = _as_utc_datetime(payload["iat"])
            not_before = _as_utc_datetime(payload["nbf"])
            expires_at = _as_utc_datetime(payload["exp"])
        except (jwt.PyJWTError, KeyError, TypeError, ValueError):
            raise AccessTokenInvalid from None

        return AccessTokenClaims(
            user_id=user_id,
            jti=jti,
            issued_at=issued_at,
            not_before=not_before,
            expires_at=expires_at,
        )


def _as_utc_datetime(value: object) -> datetime:
    if not isinstance(value, int | float):
        raise TypeError("numeric timestamp required")
    return datetime.fromtimestamp(value, tz=UTC)
