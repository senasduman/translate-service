from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from translaguard.application.authentication import (
    AuthenticateAccessToken,
    LoginUser,
    LogoutSession,
    RegisterUser,
    RotateRefreshToken,
)
from translaguard.domain.authentication import (
    AccessTokenClaims,
    AccessTokenInvalid,
    AccessTokenRevoked,
    AuthStorageUnavailable,
    BotVerificationFailed,
    InvalidCredentials,
    InvalidPassword,
    IssuedAccessToken,
    RefreshSession,
    RefreshToken,
    RefreshTokenExpired,
    RefreshTokenInvalid,
    RefreshTokenRequired,
    RotationOutcome,
    RotationResult,
    SessionReuseDetected,
    TokenDenylistUnavailable,
    User,
    Username,
    UsernameAlreadyExists,
    UserStatus,
    hash_refresh_token,
)

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)
REFRESH_TTL = 30 * 24 * 60 * 60


class FakeClock:
    def __init__(self, now: datetime = NOW) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


class FakePasswordHasher:
    def __init__(self) -> None:
        self.hashed: list[str] = []
        self.verified: list[tuple[str, str]] = []
        self.dummy_checks = 0

    async def hash(self, password: str) -> str:
        self.hashed.append(password)
        return f"hashed::{password}"

    async def verify(self, password: str, password_hash: str) -> bool:
        self.verified.append((password, password_hash))
        return password_hash == f"hashed::{password}"

    async def verify_dummy(self, password: str) -> None:
        self.dummy_checks += 1


class FakeAccessTokenService:
    def __init__(self) -> None:
        self.counter = 0
        self.issued: list[tuple[UUID, datetime]] = []
        self.claims: AccessTokenClaims | None = None

    def issue(self, *, user_id: UUID, now: datetime) -> IssuedAccessToken:
        self.counter += 1
        self.issued.append((user_id, now))
        return IssuedAccessToken(
            token=f"access-{self.counter}",
            jti=uuid4(),
            issued_at=now,
            expires_at=now + timedelta(minutes=15),
        )

    def verify(self, token: str) -> AccessTokenClaims:
        if token != "valid-access" or self.claims is None:
            raise AccessTokenInvalid
        return self.claims


class FakeRefreshTokenService:
    def __init__(self) -> None:
        self.counter = 0

    def generate(self) -> RefreshToken:
        self.counter += 1
        raw = f"refresh-{self.counter}"
        return RefreshToken(raw_token=raw, token_hash=hash_refresh_token(raw))

    def hash(self, raw_token: str) -> str:
        return hash_refresh_token(raw_token)


class FakeBotVerifier:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[str, str | None]] = []
        self.error = error

    async def verify(self, *, token: str, remote_ip: str | None) -> None:
        self.calls.append((token, remote_ip))
        if self.error is not None:
            raise self.error


class FakeDenylist:
    def __init__(self) -> None:
        self.revoked: dict[UUID, datetime] = {}
        self.error: Exception | None = None

    async def revoke(
        self, *, jti: UUID, expires_at: datetime, now: datetime
    ) -> None:
        if self.error is not None:
            raise self.error
        self.revoked[jti] = expires_at

    async def is_revoked(self, jti: UUID) -> bool:
        if self.error is not None:
            raise self.error
        return jti in self.revoked


class FakeRepository:
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.sessions: dict[UUID, RefreshSession] = {}
        self.by_hash: dict[str, UUID] = {}
        self.get_user_error: Exception | None = None

    async def create_user_with_session(
        self, user: User, session: RefreshSession
    ) -> None:
        if any(existing.username == user.username for existing in self.users.values()):
            raise UsernameAlreadyExists
        self.users[user.id] = user
        await self.add_session(session)

    async def find_user_by_username(self, username: Username) -> User | None:
        for user in self.users.values():
            if user.username == username:
                return user
        return None

    async def get_user(self, user_id: UUID) -> User | None:
        if self.get_user_error is not None:
            raise self.get_user_error
        return self.users.get(user_id)

    async def add_session(self, session: RefreshSession) -> None:
        self.sessions[session.id] = session
        self.by_hash[session.token_hash] = session.id

    async def rotate_refresh_session(
        self,
        *,
        presented_token_hash: str,
        replacement_id: UUID,
        replacement_token_hash: str,
        replacement_expires_at: datetime,
        now: datetime,
    ) -> RotationResult:
        session_id = self.by_hash.get(presented_token_hash)
        if session_id is None:
            return RotationResult(outcome=RotationOutcome.NOT_FOUND)

        record = self.sessions[session_id]
        base = {
            "user_id": record.user_id,
            "family_id": record.family_id,
        }
        if record.revoked_at is not None:
            return RotationResult(outcome=RotationOutcome.REVOKED, **base)
        if record.used_at is not None:
            self._revoke_family(record.family_id, now)
            return RotationResult(outcome=RotationOutcome.REUSED, **base)
        if record.expires_at <= now:
            self.sessions[session_id] = _replace(record, revoked_at=now)
            return RotationResult(outcome=RotationOutcome.EXPIRED, **base)

        user = self.users[record.user_id]
        if user.status is not UserStatus.ACTIVE:
            return RotationResult(outcome=RotationOutcome.ACCOUNT_INACTIVE, **base)

        self.sessions[session_id] = _replace(record, used_at=now)
        replacement = RefreshSession(
            id=replacement_id,
            user_id=record.user_id,
            family_id=record.family_id,
            token_hash=replacement_token_hash,
            created_at=now,
            expires_at=replacement_expires_at,
        )
        await self.add_session(replacement)
        return RotationResult(outcome=RotationOutcome.ROTATED, **base)

    async def revoke_family_for_token(
        self, *, token_hash: str, user_id: UUID, now: datetime
    ) -> None:
        session_id = self.by_hash.get(token_hash)
        if session_id is None:
            return
        record = self.sessions[session_id]
        if record.user_id == user_id:
            self._revoke_family(record.family_id, now)

    def _revoke_family(self, family_id: UUID, now: datetime) -> None:
        for session_id, session in list(self.sessions.items()):
            if session.family_id == family_id and session.revoked_at is None:
                self.sessions[session_id] = _replace(session, revoked_at=now)


def _replace(session: RefreshSession, **changes: object) -> RefreshSession:
    values = {
        "id": session.id,
        "user_id": session.user_id,
        "family_id": session.family_id,
        "token_hash": session.token_hash,
        "created_at": session.created_at,
        "expires_at": session.expires_at,
        "used_at": session.used_at,
        "revoked_at": session.revoked_at,
    }
    values.update(changes)
    return RefreshSession(**values)  # type: ignore[arg-type]


class Harness:
    def __init__(self) -> None:
        self.clock = FakeClock()
        self.repository = FakeRepository()
        self.password_hasher = FakePasswordHasher()
        self.access_tokens = FakeAccessTokenService()
        self.refresh_tokens = FakeRefreshTokenService()
        self.bot_verifier = FakeBotVerifier()
        self.denylist = FakeDenylist()

    def register(self) -> RegisterUser:
        return RegisterUser(
            repository=self.repository,
            password_hasher=self.password_hasher,
            access_tokens=self.access_tokens,
            refresh_tokens=self.refresh_tokens,
            bot_verifier=self.bot_verifier,
            clock=self.clock,
            refresh_token_ttl_seconds=REFRESH_TTL,
        )

    def login(self) -> LoginUser:
        return LoginUser(
            repository=self.repository,
            password_hasher=self.password_hasher,
            access_tokens=self.access_tokens,
            refresh_tokens=self.refresh_tokens,
            clock=self.clock,
            refresh_token_ttl_seconds=REFRESH_TTL,
        )

    def rotate(self) -> RotateRefreshToken:
        return RotateRefreshToken(
            repository=self.repository,
            access_tokens=self.access_tokens,
            refresh_tokens=self.refresh_tokens,
            clock=self.clock,
            refresh_token_ttl_seconds=REFRESH_TTL,
        )

    def logout(self) -> LogoutSession:
        return LogoutSession(
            repository=self.repository,
            denylist=self.denylist,
            refresh_tokens=self.refresh_tokens,
            clock=self.clock,
        )

    def authenticate(self) -> AuthenticateAccessToken:
        return AuthenticateAccessToken(
            repository=self.repository,
            access_tokens=self.access_tokens,
            denylist=self.denylist,
        )


async def register_user(harness: Harness):
    return await harness.register().execute(
        username=" Test.User ",
        password="correct horse battery staple",
        turnstile_token="turnstile-token",
        remote_ip="203.0.113.10",
    )


async def test_register_hashes_password_and_stores_only_refresh_digest() -> None:
    harness = Harness()

    result = await register_user(harness)

    assert harness.bot_verifier.calls == [("turnstile-token", "203.0.113.10")]
    assert harness.password_hasher.hashed == ["correct horse battery staple"]
    user = harness.repository.users[result.user.id]
    assert user.username == Username("test.user")
    assert user.password_hash == "hashed::correct horse battery staple"
    assert user.password_hash != "correct horse battery staple"

    session = next(
        session
        for session in harness.repository.sessions.values()
        if session.user_id == user.id
    )
    assert session.token_hash == hash_refresh_token(result.refresh_token)
    assert result.refresh_token not in {s.token_hash for s in harness.repository.sessions.values()}
    assert session.family_id == session.id
    assert session.expires_at == NOW + timedelta(seconds=REFRESH_TTL)
    assert result.access_token == "access-1"
    assert result.access_expires_in_seconds == 900


async def test_register_rejects_duplicate_username_before_hashing() -> None:
    harness = Harness()
    await register_user(harness)
    harness.password_hasher.hashed.clear()

    with pytest.raises(UsernameAlreadyExists):
        await harness.register().execute(
            username="TEST.USER",
            password="another correct horse battery",
            turnstile_token="turnstile-token",
            remote_ip=None,
        )

    assert harness.password_hasher.hashed == []


async def test_register_fails_closed_when_bot_verification_fails() -> None:
    harness = Harness()
    harness.bot_verifier.error = BotVerificationFailed()

    with pytest.raises(BotVerificationFailed):
        await register_user(harness)

    assert harness.repository.users == {}
    assert harness.password_hasher.hashed == []


async def test_register_rejects_short_password() -> None:
    harness = Harness()

    with pytest.raises(InvalidPassword):
        await harness.register().execute(
            username="test.user",
            password="too-short",
            turnstile_token="turnstile-token",
            remote_ip=None,
        )

    assert harness.bot_verifier.calls == []


async def test_login_uses_dummy_verification_for_unknown_username() -> None:
    harness = Harness()

    with pytest.raises(InvalidCredentials):
        await harness.login().execute(
            username="missing.user",
            password="correct horse battery staple",
        )

    assert harness.password_hasher.dummy_checks == 1
    assert harness.password_hasher.verified == []


async def test_login_returns_generic_failure_for_wrong_password() -> None:
    harness = Harness()
    await register_user(harness)

    with pytest.raises(InvalidCredentials):
        await harness.login().execute(
            username="test.user",
            password="wrong password value",
        )


async def test_login_issues_new_session_for_valid_credentials() -> None:
    harness = Harness()
    await register_user(harness)
    harness.clock.current = NOW + timedelta(days=1)

    result = await harness.login().execute(
        username="TEST.USER",
        password="correct horse battery staple",
    )

    assert result.user.username == Username("test.user")
    assert result.refresh_token == "refresh-2"
    assert len(harness.repository.sessions) == 2


async def test_login_rejects_disabled_account_without_revealing_it() -> None:
    harness = Harness()
    result = await register_user(harness)
    harness.repository.users[result.user.id] = User(
        id=result.user.id,
        username=result.user.username,
        password_hash=result.user.password_hash,
        status=UserStatus.DISABLED,
        created_at=result.user.created_at,
        updated_at=result.user.updated_at,
    )

    with pytest.raises(InvalidCredentials, match="Invalid username or password"):
        await harness.login().execute(
            username="test.user",
            password="correct horse battery staple",
        )


async def test_login_bounds_oversized_password_work() -> None:
    harness = Harness()

    with pytest.raises(InvalidCredentials):
        await harness.login().execute(
            username="test.user",
            password="x" * 129,
        )

    assert harness.password_hasher.dummy_checks == 1
    assert harness.password_hasher.verified == []


async def test_refresh_requires_a_token() -> None:
    harness = Harness()

    with pytest.raises(RefreshTokenRequired):
        await harness.rotate().execute(refresh_token="")


async def test_refresh_rotates_and_preserves_family() -> None:
    harness = Harness()
    registered = await register_user(harness)
    harness.clock.current = NOW + timedelta(minutes=5)

    rotated = await harness.rotate().execute(
        refresh_token=registered.refresh_token
    )

    assert rotated.refresh_token != registered.refresh_token
    assert rotated.refresh_token == "refresh-2"
    old_session = min(
        harness.repository.sessions.values(),
        key=lambda session: session.created_at,
    )
    replacement = max(
        harness.repository.sessions.values(),
        key=lambda session: session.created_at,
    )
    assert old_session.used_at is not None
    assert replacement.family_id == old_session.family_id
    assert replacement.used_at is None


async def test_reusing_rotated_token_revokes_complete_family() -> None:
    harness = Harness()
    registered = await register_user(harness)
    harness.clock.current = NOW + timedelta(minutes=5)
    await harness.rotate().execute(refresh_token=registered.refresh_token)

    with pytest.raises(SessionReuseDetected):
        await harness.rotate().execute(refresh_token=registered.refresh_token)

    assert all(
        session.revoked_at is not None
        for session in harness.repository.sessions.values()
    )


async def test_refresh_rejects_unknown_and_expired_tokens() -> None:
    harness = Harness()

    with pytest.raises(RefreshTokenInvalid):
        await harness.rotate().execute(refresh_token="unknown")

    registered = await register_user(harness)
    session = next(
        session
        for session in harness.repository.sessions.values()
        if session.user_id == registered.user.id
    )
    harness.repository.sessions[session.id] = RefreshSession(
        id=session.id,
        user_id=session.user_id,
        family_id=session.family_id,
        token_hash=session.token_hash,
        created_at=NOW - timedelta(days=2),
        expires_at=NOW - timedelta(days=1),
    )

    with pytest.raises(RefreshTokenExpired):
        await harness.rotate().execute(refresh_token=registered.refresh_token)


async def test_refresh_rejects_inactive_account() -> None:
    harness = Harness()
    registered = await register_user(harness)
    user = harness.repository.users[registered.user.id]
    harness.repository.users[user.id] = User(
        id=user.id,
        username=user.username,
        password_hash=user.password_hash,
        status=UserStatus.DISABLED,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )

    with pytest.raises(RefreshTokenInvalid):
        await harness.rotate().execute(refresh_token=registered.refresh_token)


async def test_logout_revokes_family_and_denylists_access_jti() -> None:
    harness = Harness()
    registered = await register_user(harness)
    jti = uuid4()

    await harness.logout().execute(
        user_id=registered.user.id,
        jti=jti,
        access_expires_at=NOW + timedelta(minutes=10),
        refresh_token=registered.refresh_token,
    )

    assert all(
        session.revoked_at is not None
        for session in harness.repository.sessions.values()
    )
    assert harness.denylist.revoked[jti] == NOW + timedelta(minutes=10)


async def test_logout_denylists_jti_without_refresh_token() -> None:
    harness = Harness()
    jti = uuid4()

    await harness.logout().execute(
        user_id=uuid4(),
        jti=jti,
        access_expires_at=NOW + timedelta(minutes=10),
        refresh_token=None,
    )

    assert harness.denylist.revoked[jti] == NOW + timedelta(minutes=10)


async def test_authenticate_checks_denylist_and_active_user() -> None:
    harness = Harness()
    registered = await register_user(harness)
    claims = AccessTokenClaims(
        user_id=registered.user.id,
        jti=uuid4(),
        issued_at=NOW,
        not_before=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )
    harness.access_tokens.claims = claims

    authenticated = await harness.authenticate().execute(
        access_token="valid-access"
    )

    assert authenticated.user.id == registered.user.id
    assert authenticated.claims == claims


async def test_authenticate_rejects_revoked_token() -> None:
    harness = Harness()
    registered = await register_user(harness)
    jti = uuid4()
    harness.access_tokens.claims = AccessTokenClaims(
        user_id=registered.user.id,
        jti=jti,
        issued_at=NOW,
        not_before=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )
    harness.denylist.revoked[jti] = NOW + timedelta(minutes=15)

    with pytest.raises(AccessTokenRevoked):
        await harness.authenticate().execute(access_token="valid-access")


async def test_authenticate_fails_closed_when_denylist_is_unavailable() -> None:
    harness = Harness()
    registered = await register_user(harness)
    harness.access_tokens.claims = AccessTokenClaims(
        user_id=registered.user.id,
        jti=uuid4(),
        issued_at=NOW,
        not_before=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )
    harness.denylist.error = TokenDenylistUnavailable()

    with pytest.raises(TokenDenylistUnavailable):
        await harness.authenticate().execute(access_token="valid-access")


async def test_authenticate_rejects_storage_failure() -> None:
    harness = Harness()
    registered = await register_user(harness)
    harness.access_tokens.claims = AccessTokenClaims(
        user_id=registered.user.id,
        jti=uuid4(),
        issued_at=NOW,
        not_before=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )

    harness.repository.get_user_error = AuthStorageUnavailable()

    with pytest.raises(AuthStorageUnavailable):
        await harness.authenticate().execute(access_token="valid-access")
