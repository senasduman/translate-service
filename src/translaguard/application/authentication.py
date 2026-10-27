"""Application use cases for registration, login, and session lifecycle."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from translaguard.domain.authentication import (
    MAX_PASSWORD_LENGTH,
    AccessTokenClaims,
    AccessTokenInvalid,
    AccessTokenRevoked,
    AccessTokenService,
    AuthRepository,
    BotVerifier,
    Clock,
    InvalidCredentials,
    InvalidUsername,
    JtiDenylist,
    PasswordHasher,
    RefreshSession,
    RefreshToken,
    RefreshTokenExpired,
    RefreshTokenInvalid,
    RefreshTokenRequired,
    RefreshTokenService,
    RotationOutcome,
    SessionReuseDetected,
    User,
    Username,
    UsernameAlreadyExists,
    UserStatus,
    validate_password,
)


@dataclass(frozen=True, slots=True)
class AuthSession:
    """Credentials returned after registration or login."""

    user: User
    access_token: str
    access_expires_in_seconds: int
    refresh_token: str
    refresh_expires_at: datetime


@dataclass(frozen=True, slots=True)
class RotatedSession:
    """Credentials returned after a successful refresh rotation."""

    access_token: str
    access_expires_in_seconds: int
    refresh_token: str
    refresh_expires_at: datetime


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Validated access-token claims and the corresponding active user."""

    user: User
    claims: AccessTokenClaims


def _access_expires_in(issued_at: datetime, expires_at: datetime) -> int:
    return max(0, int((expires_at - issued_at).total_seconds()))


class _SessionIssuer:
    """Create a refresh token and its first session row."""

    def __init__(
        self, refresh_tokens: RefreshTokenService, refresh_token_ttl_seconds: int
    ) -> None:
        self._refresh_tokens = refresh_tokens
        self._ttl = refresh_token_ttl_seconds

    def issue(self, *, user_id: UUID, now: datetime) -> tuple[RefreshToken, RefreshSession]:
        session_id = uuid4()
        token = self._refresh_tokens.generate()
        session = RefreshSession(
            id=session_id,
            user_id=user_id,
            family_id=session_id,
            token_hash=token.token_hash,
            created_at=now,
            expires_at=now + timedelta(seconds=self._ttl),
        )
        return token, session


class RegisterUser:
    def __init__(
        self,
        *,
        repository: AuthRepository,
        password_hasher: PasswordHasher,
        access_tokens: AccessTokenService,
        refresh_tokens: RefreshTokenService,
        bot_verifier: BotVerifier,
        clock: Clock,
        refresh_token_ttl_seconds: int,
    ) -> None:
        self._repository = repository
        self._password_hasher = password_hasher
        self._access_tokens = access_tokens
        self._sessions = _SessionIssuer(refresh_tokens, refresh_token_ttl_seconds)
        self._bot_verifier = bot_verifier
        self._clock = clock

    async def execute(
        self,
        *,
        username: str,
        password: str,
        turnstile_token: str,
        remote_ip: str | None,
    ) -> AuthSession:
        parsed_username = Username.parse(username)
        validate_password(password)
        await self._bot_verifier.verify(
            token=turnstile_token,
            remote_ip=remote_ip,
        )

        # Avoid expensive hashing when the name is already taken. The database
        # constraint still closes the race between this check and the insert.
        if await self._repository.find_user_by_username(parsed_username) is not None:
            raise UsernameAlreadyExists

        now = self._clock.now()
        password_hash = await self._password_hasher.hash(password)
        user = User(
            id=uuid4(),
            username=parsed_username,
            password_hash=password_hash,
            status=UserStatus.ACTIVE,
            created_at=now,
            updated_at=now,
        )
        refresh_token, session = self._sessions.issue(user_id=user.id, now=now)
        await self._repository.create_user_with_session(user, session)

        access = self._access_tokens.issue(user_id=user.id, now=now)
        return AuthSession(
            user=user,
            access_token=access.token,
            access_expires_in_seconds=_access_expires_in(now, access.expires_at),
            refresh_token=refresh_token.raw_token,
            refresh_expires_at=session.expires_at,
        )


class LoginUser:
    def __init__(
        self,
        *,
        repository: AuthRepository,
        password_hasher: PasswordHasher,
        access_tokens: AccessTokenService,
        refresh_tokens: RefreshTokenService,
        clock: Clock,
        refresh_token_ttl_seconds: int,
    ) -> None:
        self._repository = repository
        self._password_hasher = password_hasher
        self._access_tokens = access_tokens
        self._sessions = _SessionIssuer(refresh_tokens, refresh_token_ttl_seconds)
        self._clock = clock

    async def execute(self, *, username: str, password: str) -> AuthSession:
        # Bound password work before touching the configured amount of memory.
        if len(password) > MAX_PASSWORD_LENGTH:
            await self._password_hasher.verify_dummy("invalid-password")
            raise InvalidCredentials

        try:
            parsed_username = Username.parse(username)
        except InvalidUsername:
            await self._password_hasher.verify_dummy(password)
            raise InvalidCredentials from None

        user = await self._repository.find_user_by_username(parsed_username)
        if user is None:
            # Equalize the expensive path for unknown usernames.
            await self._password_hasher.verify_dummy(password)
            raise InvalidCredentials

        valid = await self._password_hasher.verify(password, user.password_hash)
        if not valid or user.status is not UserStatus.ACTIVE:
            raise InvalidCredentials

        now = self._clock.now()
        refresh_token, session = self._sessions.issue(user_id=user.id, now=now)
        await self._repository.add_session(session)

        access = self._access_tokens.issue(user_id=user.id, now=now)
        return AuthSession(
            user=user,
            access_token=access.token,
            access_expires_in_seconds=_access_expires_in(now, access.expires_at),
            refresh_token=refresh_token.raw_token,
            refresh_expires_at=session.expires_at,
        )


class RotateRefreshToken:
    def __init__(
        self,
        *,
        repository: AuthRepository,
        access_tokens: AccessTokenService,
        refresh_tokens: RefreshTokenService,
        clock: Clock,
        refresh_token_ttl_seconds: int,
    ) -> None:
        self._repository = repository
        self._access_tokens = access_tokens
        self._refresh_tokens = refresh_tokens
        self._clock = clock
        self._ttl = refresh_token_ttl_seconds

    async def execute(self, *, refresh_token: str) -> RotatedSession:
        if not refresh_token:
            raise RefreshTokenRequired

        now = self._clock.now()
        replacement = self._refresh_tokens.generate()
        replacement_expires_at = now + timedelta(seconds=self._ttl)
        result = await self._repository.rotate_refresh_session(
            presented_token_hash=self._refresh_tokens.hash(refresh_token),
            replacement_id=uuid4(),
            replacement_token_hash=replacement.token_hash,
            replacement_expires_at=replacement_expires_at,
            now=now,
        )

        if result.outcome is RotationOutcome.REUSED:
            raise SessionReuseDetected
        if result.outcome is RotationOutcome.EXPIRED:
            raise RefreshTokenExpired
        if result.outcome is not RotationOutcome.ROTATED:
            raise RefreshTokenInvalid

        if result.user_id is None:
            raise RuntimeError("A rotated session is missing its user id.")
        access = self._access_tokens.issue(user_id=result.user_id, now=now)
        return RotatedSession(
            access_token=access.token,
            access_expires_in_seconds=_access_expires_in(now, access.expires_at),
            refresh_token=replacement.raw_token,
            refresh_expires_at=replacement_expires_at,
        )


class LogoutSession:
    def __init__(
        self,
        *,
        repository: AuthRepository,
        denylist: JtiDenylist,
        refresh_tokens: RefreshTokenService,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._denylist = denylist
        self._refresh_tokens = refresh_tokens
        self._clock = clock

    async def execute(
        self,
        *,
        user_id: UUID,
        jti: UUID,
        access_expires_at: datetime,
        refresh_token: str | None,
    ) -> None:
        now = self._clock.now()

        # The long-lived credential is revoked first so a Redis outage cannot
        # leave a usable refresh token behind.
        if refresh_token:
            await self._repository.revoke_family_for_token(
                token_hash=self._refresh_tokens.hash(refresh_token),
                user_id=user_id,
                now=now,
            )

        await self._denylist.revoke(
            jti=jti,
            expires_at=access_expires_at,
            now=now,
        )


class AuthenticateAccessToken:
    def __init__(
        self,
        *,
        repository: AuthRepository,
        access_tokens: AccessTokenService,
        denylist: JtiDenylist,
    ) -> None:
        self._repository = repository
        self._access_tokens = access_tokens
        self._denylist = denylist

    async def execute(self, *, access_token: str) -> AuthenticatedUser:
        claims = self._access_tokens.verify(access_token)

        if await self._denylist.is_revoked(claims.jti):
            raise AccessTokenRevoked

        user = await self._repository.get_user(claims.user_id)
        if user is None or user.status is not UserStatus.ACTIVE:
            raise AccessTokenInvalid

        return AuthenticatedUser(user=user, claims=claims)


@dataclass(frozen=True, slots=True)
class Authentication:
    """Composed authentication use cases used by the HTTP layer."""

    register: RegisterUser
    login: LoginUser
    rotate: RotateRefreshToken
    logout: LogoutSession
    authenticate: AuthenticateAccessToken
