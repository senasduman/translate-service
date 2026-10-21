"""Transport schemas for authentication endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from translaguard.application.authentication import (
    AuthSession,
    RotatedSession,
)
from translaguard.domain.authentication import User


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    password: SecretStr
    turnstile_token: SecretStr = Field(min_length=1, max_length=4096)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    password: SecretStr


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: SecretStr | None = None


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: SecretStr | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    username: str
    created_at: datetime

    @classmethod
    def from_user(cls, user: User) -> UserResponse:
        return cls(
            id=user.id,
            username=user.username.value,
            created_at=user.created_at,
        )


class AuthResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_token: str
    user: UserResponse

    @classmethod
    def from_session(cls, session: AuthSession) -> AuthResponse:
        return cls(
            access_token=session.access_token,
            expires_in=session.access_expires_in_seconds,
            refresh_token=session.refresh_token,
            user=UserResponse.from_user(session.user),
        )


class RefreshResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_token: str

    @classmethod
    def from_rotated_session(cls, session: RotatedSession) -> RefreshResponse:
        return cls(
            access_token=session.access_token,
            expires_in=session.access_expires_in_seconds,
            refresh_token=session.refresh_token,
        )
