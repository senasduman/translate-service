import asyncio
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)

from translaguard.domain.authentication import (
    RefreshSession,
    RotationResult,
    User,
    Username,
    UsernameAlreadyExists,
    UserStatus,
    hash_refresh_token,
)
from translaguard.infrastructure.persistence.auth_repository import (
    SqlAlchemyAuthRepository,
)
from translaguard.infrastructure.persistence.base import Base
from translaguard.infrastructure.persistence.models import RefreshSessionRecord

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        TEST_DATABASE_URL is None,
        reason="TEST_DATABASE_URL is required for PostgreSQL integration tests",
    ),
]

NOW = datetime.now(UTC)
TTL = timedelta(days=30)


@dataclass
class IntegrationHarness:
    repository: SqlAlchemyAuthRepository
    engine: AsyncEngine


@pytest.fixture
async def harness() -> AsyncIterator[IntegrationHarness]:
    assert TEST_DATABASE_URL is not None
    engine = create_async_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await connection.execute(
                text("TRUNCATE TABLE refresh_sessions, users CASCADE")
            )
        yield IntegrationHarness(
            repository=SqlAlchemyAuthRepository(
                async_sessionmaker(engine, expire_on_commit=False)
            ),
            engine=engine,
        )
    finally:
        await engine.dispose()


def make_user(username: str = "test.user") -> User:
    return User(
        id=uuid4(),
        username=Username(username),
        password_hash="$argon2id$test-hash",
        status=UserStatus.ACTIVE,
        created_at=NOW,
        updated_at=NOW,
    )


def make_session(
    user: User,
    *,
    raw_token: str,
    created_at: datetime = NOW,
    expires_at: datetime = NOW + TTL,
) -> RefreshSession:
    return RefreshSession(
        id=uuid4(),
        user_id=user.id,
        family_id=uuid4(),
        token_hash=hash_refresh_token(raw_token),
        created_at=created_at,
        expires_at=expires_at,
    )


async def read_session(
    engine: AsyncEngine, token_hash: str
) -> RefreshSessionRecord | None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        result = await session.scalars(
            select(RefreshSessionRecord).where(
                RefreshSessionRecord.token_hash == token_hash
            )
        )
        return result.one_or_none()


async def read_all_sessions(engine: AsyncEngine) -> list[RefreshSessionRecord]:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        result = await session.scalars(select(RefreshSessionRecord))
        return list(result)


async def test_persists_user_and_only_refresh_token_digest(
    harness: IntegrationHarness,
) -> None:
    user = make_user()
    raw_token = "opaque-refresh-token"
    session = make_session(user, raw_token=raw_token)

    await harness.repository.create_user_with_session(user, session)

    found = await harness.repository.find_user_by_username(user.username)
    assert found is not None
    assert found.id == user.id
    assert found.username == user.username
    assert found.password_hash == user.password_hash
    assert (await harness.repository.get_user(user.id)) == found

    stored = await read_session(harness.engine, hash_refresh_token(raw_token))
    assert stored is not None
    assert stored.token_hash == hash_refresh_token(raw_token)
    assert stored.token_hash != raw_token


async def test_rotation_consumes_old_token_and_creates_replacement(
    harness: IntegrationHarness,
) -> None:
    user = make_user()
    raw_token = "first-refresh-token"
    session = make_session(user, raw_token=raw_token)
    await harness.repository.create_user_with_session(user, session)

    replacement_raw = "replacement-refresh-token"
    result = await harness.repository.rotate_refresh_session(
        presented_token_hash=hash_refresh_token(raw_token),
        replacement_id=uuid4(),
        replacement_token_hash=hash_refresh_token(replacement_raw),
        replacement_expires_at=NOW + TTL,
        now=NOW,
    )

    assert result.outcome.value == "rotated"
    assert result.user_id == user.id

    old = await read_session(harness.engine, hash_refresh_token(raw_token))
    replacement = await read_session(
        harness.engine, hash_refresh_token(replacement_raw)
    )
    assert old is not None and replacement is not None
    assert old.used_at is not None
    assert old.revoked_at is None
    assert replacement.used_at is None
    assert replacement.family_id == old.family_id


async def test_reusing_a_rotated_token_revokes_the_whole_family(
    harness: IntegrationHarness,
) -> None:
    user = make_user()
    raw_token = "first-refresh-token"
    session = make_session(user, raw_token=raw_token)
    await harness.repository.create_user_with_session(user, session)
    replacement_raw = "replacement-refresh-token"
    await harness.repository.rotate_refresh_session(
        presented_token_hash=hash_refresh_token(raw_token),
        replacement_id=uuid4(),
        replacement_token_hash=hash_refresh_token(replacement_raw),
        replacement_expires_at=NOW + TTL,
        now=NOW,
    )

    replay = await harness.repository.rotate_refresh_session(
        presented_token_hash=hash_refresh_token(raw_token),
        replacement_id=uuid4(),
        replacement_token_hash=hash_refresh_token("never-issued"),
        replacement_expires_at=NOW + TTL,
        now=NOW,
    )

    assert replay.outcome.value == "reused"
    rows = await read_all_sessions(harness.engine)
    assert len(rows) == 2
    assert all(row.revoked_at is not None for row in rows)


async def test_concurrent_refresh_requests_cannot_both_succeed(
    harness: IntegrationHarness,
) -> None:
    user = make_user()
    raw_token = "concurrent-refresh-token"
    session = make_session(user, raw_token=raw_token)
    await harness.repository.create_user_with_session(user, session)

    async def rotate(index: int) -> RotationResult:
        return await harness.repository.rotate_refresh_session(
            presented_token_hash=hash_refresh_token(raw_token),
            replacement_id=uuid4(),
            replacement_token_hash=hash_refresh_token(f"replacement-{index}"),
            replacement_expires_at=NOW + TTL,
            now=NOW,
        )

    first, second = await asyncio.gather(rotate(1), rotate(2))

    assert {first.outcome.value, second.outcome.value} == {"rotated", "reused"}
    rows = await read_all_sessions(harness.engine)
    assert len(rows) == 2
    assert all(row.revoked_at is not None for row in rows)


async def test_expired_refresh_token_is_rejected_and_revoked(
    harness: IntegrationHarness,
) -> None:
    user = make_user()
    raw_token = "expired-refresh-token"
    session = make_session(
        user,
        raw_token=raw_token,
        created_at=NOW - timedelta(days=2),
        expires_at=NOW - timedelta(days=1),
    )
    await harness.repository.create_user_with_session(user, session)

    result = await harness.repository.rotate_refresh_session(
        presented_token_hash=hash_refresh_token(raw_token),
        replacement_id=uuid4(),
        replacement_token_hash=hash_refresh_token("unused"),
        replacement_expires_at=NOW + TTL,
        now=NOW,
    )

    assert result.outcome.value == "expired"
    stored = await read_session(harness.engine, hash_refresh_token(raw_token))
    assert stored is not None
    assert stored.revoked_at is not None


async def test_inactive_account_cannot_rotate(
    harness: IntegrationHarness,
) -> None:
    user = make_user()
    disabled_user = User(
        id=user.id,
        username=user.username,
        password_hash=user.password_hash,
        status=UserStatus.DISABLED,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )
    session = make_session(disabled_user, raw_token="inactive-refresh-token")
    await harness.repository.create_user_with_session(disabled_user, session)

    result = await harness.repository.rotate_refresh_session(
        presented_token_hash=hash_refresh_token("inactive-refresh-token"),
        replacement_id=uuid4(),
        replacement_token_hash=hash_refresh_token("unused"),
        replacement_expires_at=NOW + TTL,
        now=NOW,
    )

    assert result.outcome.value == "account_inactive"
    stored = await read_session(
        harness.engine, hash_refresh_token("inactive-refresh-token")
    )
    assert stored is not None
    assert stored.used_at is None


async def test_duplicate_username_maps_to_domain_conflict(
    harness: IntegrationHarness,
) -> None:
    first = make_user("duplicate.user")
    await harness.repository.create_user_with_session(
        first, make_session(first, raw_token="first-token")
    )
    second = make_user("duplicate.user")

    with pytest.raises(UsernameAlreadyExists):
        await harness.repository.create_user_with_session(
            second, make_session(second, raw_token="second-token")
        )


async def test_concurrent_duplicate_username_maps_to_domain_conflict(
    harness: IntegrationHarness,
) -> None:
    users = [make_user("race.user"), make_user("race.user")]

    async def create(user: User) -> None:
        await harness.repository.create_user_with_session(
            user, make_session(user, raw_token=f"token-{user.id}")
        )

    results = await asyncio.gather(
        create(users[0]), create(users[1]), return_exceptions=True
    )

    successes = [result for result in results if not isinstance(result, Exception)]
    failures = [result for result in results if isinstance(result, Exception)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert isinstance(failures[0], UsernameAlreadyExists)


async def test_logout_revocation_is_scoped_to_the_token_owner(
    harness: IntegrationHarness,
) -> None:
    first = make_user("first.user")
    second = make_user("second.user")
    first_session = make_session(first, raw_token="first-token")
    second_session = make_session(second, raw_token="second-token")
    await harness.repository.create_user_with_session(first, first_session)
    await harness.repository.create_user_with_session(second, second_session)

    await harness.repository.revoke_family_for_token(
        token_hash=hash_refresh_token("second-token"),
        user_id=first.id,
        now=NOW,
    )

    second_stored = await read_session(
        harness.engine, hash_refresh_token("second-token")
    )
    assert second_stored is not None
    assert second_stored.revoked_at is None

    await harness.repository.revoke_family_for_token(
        token_hash=hash_refresh_token("second-token"),
        user_id=second.id,
        now=NOW,
    )
    second_stored = await read_session(
        harness.engine, hash_refresh_token("second-token")
    )
    assert second_stored is not None
    assert second_stored.revoked_at is not None
