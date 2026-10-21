"""Authentication entities, value objects, errors, and core-owned ports."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

_USERNAME_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9._-]{1,30}[a-z0-9])?")
_TOKEN_HASH_PATTERN = re.compile(r"[0-9a-f]{64}")


class AuthErrorKind(StrEnum):
    """Transport-neutral category used to select a public HTTP status."""

    VALIDATION = "validation"
    UNAUTHORIZED = "unauthorized"
    CONFLICT = "conflict"
    BAD_REQUEST = "bad_request"
    UNAVAILABLE = "unavailable"


class AuthenticationError(Exception):
    """Base class for safe, stable authentication failures."""

    kind: AuthErrorKind = AuthErrorKind.UNAUTHORIZED
    code: str = "AUTH_ERROR"
    detail: str = "Authentication failed."

    def __init__(self, detail: str | None = None) -> None:
        if detail is not None:
            self.detail = detail
        super().__init__(self.detail)


class InvalidUsername(AuthenticationError):
    kind = AuthErrorKind.VALIDATION
    code = "AUTH_INVALID_USERNAME"
    detail = (
        "Username must be 3-32 characters: lowercase letters, digits, '.', '_' or '-'."
    )


class InvalidPassword(AuthenticationError):
    kind = AuthErrorKind.VALIDATION
    code = "AUTH_INVALID_PASSWORD"
    detail = "Password must be between 12 and 128 characters."


class UsernameAlreadyExists(AuthenticationError):
    kind = AuthErrorKind.CONFLICT
    code = "AUTH_USERNAME_TAKEN"
    detail = "That username is already registered."


class InvalidCredentials(AuthenticationError):
    kind = AuthErrorKind.UNAUTHORIZED
    code = "AUTH_INVALID_CREDENTIALS"
    detail = "Invalid username or password."


class AccessTokenInvalid(AuthenticationError):
    kind = AuthErrorKind.UNAUTHORIZED
    code = "AUTH_TOKEN_INVALID"
    detail = "The access token is invalid or expired."


class AccessTokenRevoked(AuthenticationError):
    kind = AuthErrorKind.UNAUTHORIZED
    code = "AUTH_TOKEN_REVOKED"
    detail = "The access token has been revoked."


class RefreshTokenRequired(AuthenticationError):
    kind = AuthErrorKind.UNAUTHORIZED
    code = "AUTH_REFRESH_REQUIRED"
    detail = "A refresh token is required."


class RefreshTokenInvalid(AuthenticationError):
    kind = AuthErrorKind.UNAUTHORIZED
    code = "AUTH_REFRESH_INVALID"
    detail = "The refresh token is invalid."


class RefreshTokenExpired(AuthenticationError):
    kind = AuthErrorKind.UNAUTHORIZED
    code = "AUTH_REFRESH_EXPIRED"
    detail = "The refresh token has expired."


class SessionReuseDetected(AuthenticationError):
    kind = AuthErrorKind.UNAUTHORIZED
    code = "AUTH_SESSION_REUSE_DETECTED"
    detail = "Refresh token reuse detected; the session family was revoked."


class BotVerificationFailed(AuthenticationError):
    kind = AuthErrorKind.BAD_REQUEST
    code = "AUTH_BOT_CHECK_FAILED"
    detail = "The registration challenge could not be verified."


class BotVerificationUnavailable(AuthenticationError):
    kind = AuthErrorKind.UNAVAILABLE
    code = "AUTH_BOT_CHECK_UNAVAILABLE"
    detail = "Registration verification is temporarily unavailable."


class TokenDenylistUnavailable(AuthenticationError):
    kind = AuthErrorKind.UNAVAILABLE
    code = "AUTH_REVOCATION_UNAVAILABLE"
    detail = "Session revocation is temporarily unavailable."


class AuthStorageUnavailable(AuthenticationError):
    kind = AuthErrorKind.UNAVAILABLE
    code = "AUTH_STORAGE_UNAVAILABLE"
    detail = "Authentication storage is temporarily unavailable."


@dataclass(frozen=True, slots=True, order=True)
class Username:
    """Normalized, case-insensitive account name."""

    value: str

    def __post_init__(self) -> None:
        if _USERNAME_PATTERN.fullmatch(self.value) is None:
            raise InvalidUsername

    @classmethod
    def parse(cls, raw: str) -> Username:
        normalized = raw.strip().lower()
        try:
            return cls(normalized)
        except InvalidUsername:
            raise InvalidUsername from None

    def __str__(self) -> str:
        return self.value


def validate_password(password: str) -> None:
    """Validate a new password without normalizing or echoing its value."""

    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise InvalidPassword


def hash_refresh_token(raw_token: str) -> str:
    """Return the one-way digest that may be stored in PostgreSQL."""

    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class User:
    id: UUID
    username: Username
    password_hash: str
    status: UserStatus
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        if not self.password_hash:
            raise ValueError("password_hash must not be empty")


@dataclass(frozen=True, slots=True)
class RefreshSession:
    id: UUID
    user_id: UUID
    family_id: UUID
    token_hash: str
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None = None
    revoked_at: datetime | None = None

    def __post_init__(self) -> None:
        if _TOKEN_HASH_PATTERN.fullmatch(self.token_hash) is None:
            raise ValueError("token_hash must be a lowercase SHA-256 hex digest")
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be later than created_at")


@dataclass(frozen=True, slots=True)
class RefreshToken:
    raw_token: str
    token_hash: str

    def __post_init__(self) -> None:
        if not self.raw_token:
            raise ValueError("raw_token must not be empty")
        if hash_refresh_token(self.raw_token) != self.token_hash:
            raise ValueError("token_hash does not match raw_token")


@dataclass(frozen=True, slots=True)
class IssuedAccessToken:
    token: str
    jti: UUID
    issued_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: UUID
    jti: UUID
    issued_at: datetime
    not_before: datetime
    expires_at: datetime


class RotationOutcome(StrEnum):
    ROTATED = "rotated"
    NOT_FOUND = "not_found"
    EXPIRED = "expired"
    REVOKED = "revoked"
    REUSED = "reused"
    ACCOUNT_INACTIVE = "account_inactive"


@dataclass(frozen=True, slots=True)
class RotationResult:
    outcome: RotationOutcome
    user_id: UUID | None = None
    family_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.outcome is not RotationOutcome.NOT_FOUND and (
            self.user_id is None or self.family_id is None
        ):
            raise ValueError("matched rotations must identify the user and family")


class Clock(Protocol):
    def now(self) -> datetime:
        """Return the current timezone-aware UTC time."""


class PasswordHasher(Protocol):
    async def hash(self, password: str) -> str:
        """Hash a password with the configured password-hashing algorithm."""

    async def verify(self, password: str, password_hash: str) -> bool:
        """Verify a password without raising for a mismatch."""

    async def verify_dummy(self, password: str) -> None:
        """Spend comparable work when no real account or hash exists."""


class AccessTokenService(Protocol):
    def issue(self, *, user_id: UUID, now: datetime) -> IssuedAccessToken:
        """Create a signed access token for a user."""

    def verify(self, token: str) -> AccessTokenClaims:
        """Validate signature, claims, and lifetime, or raise a safe error."""


class RefreshTokenService(Protocol):
    def generate(self) -> RefreshToken:
        """Create a high-entropy token and its storage digest."""

    def hash(self, raw_token: str) -> str:
        """Return the digest used to look up a presented refresh token."""


class BotVerifier(Protocol):
    async def verify(self, *, token: str, remote_ip: str | None) -> None:
        """Verify a registration challenge or raise a safe error."""


class JtiDenylist(Protocol):
    async def revoke(
        self, *, jti: UUID, expires_at: datetime, now: datetime
    ) -> None:
        """Store a revoked token identifier until its original expiry."""

    async def is_revoked(self, jti: UUID) -> bool:
        """Return whether a token identifier was revoked."""


class AuthRepository(Protocol):
    """Persistence operations that must preserve authentication invariants."""

    async def create_user_with_session(
        self, user: User, session: RefreshSession
    ) -> None:
        """Insert a user and first refresh session in one transaction."""

    async def find_user_by_username(self, username: Username) -> User | None:
        """Return a user for login, or ``None``."""

    async def get_user(self, user_id: UUID) -> User | None:
        """Return the current user by identifier."""

    async def add_session(self, session: RefreshSession) -> None:
        """Persist a new refresh session."""

    async def rotate_refresh_session(
        self,
        *,
        presented_token_hash: str,
        replacement_id: UUID,
        replacement_token_hash: str,
        replacement_expires_at: datetime,
        now: datetime,
    ) -> RotationResult:
        """Atomically consume a token and insert its replacement, or detect reuse."""

    async def revoke_family_for_token(
        self, *, token_hash: str, user_id: UUID, now: datetime
    ) -> None:
        """Revoke the family that owns a refresh token belonging to the user."""
