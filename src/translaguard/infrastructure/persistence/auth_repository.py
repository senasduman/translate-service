"""PostgreSQL authentication repository with atomic refresh rotation."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from translaguard.domain.authentication import (
    AuthStorageUnavailable,
    RefreshSession,
    RotationOutcome,
    RotationResult,
    User,
    Username,
    UsernameAlreadyExists,
    UserStatus,
)
from translaguard.infrastructure.persistence.models import (
    RefreshSessionRecord,
    UserRecord,
)


class SqlAlchemyAuthRepository:
    """Keep token rotation, reuse detection, and inserts inside transactions."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create_user_with_session(
        self, user: User, session: RefreshSession
    ) -> None:
        async with self._session_factory() as db:
            db.add(_user_record(user))
            try:
                # Flush the user first. The session has a foreign key but no ORM
                # relationship, so SQLAlchemy cannot infer the insert order.
                await db.flush()
                db.add(_session_record(session))
                await db.commit()
            except IntegrityError as exc:
                await db.rollback()
                if _is_username_conflict(exc):
                    raise UsernameAlreadyExists from exc
                raise AuthStorageUnavailable from exc
            except SQLAlchemyError as exc:
                await db.rollback()
                raise AuthStorageUnavailable from exc

    async def find_user_by_username(self, username: Username) -> User | None:
        try:
            async with self._session_factory() as db:
                record = await db.scalar(
                    select(UserRecord).where(UserRecord.username == username.value)
                )
        except SQLAlchemyError as exc:
            raise AuthStorageUnavailable from exc
        return _to_user(record) if record is not None else None

    async def get_user(self, user_id: UUID) -> User | None:
        try:
            async with self._session_factory() as db:
                record = await db.get(UserRecord, user_id)
        except SQLAlchemyError as exc:
            raise AuthStorageUnavailable from exc
        return _to_user(record) if record is not None else None

    async def add_session(self, session: RefreshSession) -> None:
        try:
            async with self._session_factory() as db:
                db.add(_session_record(session))
                await db.commit()
        except SQLAlchemyError as exc:
            raise AuthStorageUnavailable from exc

    async def rotate_refresh_session(
        self,
        *,
        presented_token_hash: str,
        replacement_id: UUID,
        replacement_token_hash: str,
        replacement_expires_at: datetime,
        now: datetime,
    ) -> RotationResult:
        try:
            async with self._session_factory() as db, db.begin():
                row = (
                    await db.execute(
                        select(RefreshSessionRecord, UserRecord.status)
                        .join(
                            UserRecord,
                            UserRecord.id == RefreshSessionRecord.user_id,
                        )
                        .where(
                            RefreshSessionRecord.token_hash
                            == presented_token_hash
                        )
                        .with_for_update(of=RefreshSessionRecord)
                    )
                ).first()

                if row is None:
                    return RotationResult(outcome=RotationOutcome.NOT_FOUND)

                record, user_status = row
                result = RotationResult(
                    outcome=RotationOutcome.ROTATED,
                    user_id=record.user_id,
                    family_id=record.family_id,
                )

                if record.revoked_at is not None:
                    return RotationResult(
                        outcome=RotationOutcome.REVOKED,
                        user_id=record.user_id,
                        family_id=record.family_id,
                    )

                if record.used_at is not None:
                    await self._revoke_family(db, record.family_id, now)
                    return RotationResult(
                        outcome=RotationOutcome.REUSED,
                        user_id=record.user_id,
                        family_id=record.family_id,
                    )

                if record.expires_at <= now:
                    record.revoked_at = now
                    return RotationResult(
                        outcome=RotationOutcome.EXPIRED,
                        user_id=record.user_id,
                        family_id=record.family_id,
                    )

                if user_status != UserStatus.ACTIVE.value:
                    return RotationResult(
                        outcome=RotationOutcome.ACCOUNT_INACTIVE,
                        user_id=record.user_id,
                        family_id=record.family_id,
                    )

                record.used_at = now
                db.add(
                    RefreshSessionRecord(
                        id=replacement_id,
                        user_id=record.user_id,
                        family_id=record.family_id,
                        token_hash=replacement_token_hash,
                        created_at=now,
                        expires_at=replacement_expires_at,
                        used_at=None,
                        revoked_at=None,
                    )
                )
                return result
        except SQLAlchemyError as exc:
            raise AuthStorageUnavailable from exc

    async def revoke_family_for_token(
        self, *, token_hash: str, user_id: UUID, now: datetime
    ) -> None:
        try:
            async with self._session_factory() as db, db.begin():
                record = await db.scalar(
                    select(RefreshSessionRecord)
                    .where(
                        RefreshSessionRecord.token_hash == token_hash,
                        RefreshSessionRecord.user_id == user_id,
                    )
                    .with_for_update()
                )
                if record is not None:
                    await self._revoke_family(db, record.family_id, now)
        except SQLAlchemyError as exc:
            raise AuthStorageUnavailable from exc

    @staticmethod
    async def _revoke_family(
        db: AsyncSession, family_id: UUID, now: datetime
    ) -> None:
        await db.execute(
            update(RefreshSessionRecord)
            .where(
                RefreshSessionRecord.family_id == family_id,
                RefreshSessionRecord.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )


def _user_record(user: User) -> UserRecord:
    return UserRecord(
        id=user.id,
        username=user.username.value,
        password_hash=user.password_hash,
        status=user.status.value,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _session_record(session: RefreshSession) -> RefreshSessionRecord:
    return RefreshSessionRecord(
        id=session.id,
        user_id=session.user_id,
        family_id=session.family_id,
        token_hash=session.token_hash,
        created_at=session.created_at,
        expires_at=session.expires_at,
        used_at=session.used_at,
        revoked_at=session.revoked_at,
    )


def _to_user(record: UserRecord) -> User:
    return User(
        id=record.id,
        username=Username(record.username),
        password_hash=record.password_hash,
        status=UserStatus(record.status),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _is_username_conflict(exc: IntegrityError) -> bool:
    constraint_name = getattr(exc.orig, "constraint_name", None)
    if constraint_name == "uq_users_username":
        return True
    return "uq_users_username" in str(exc.orig)
