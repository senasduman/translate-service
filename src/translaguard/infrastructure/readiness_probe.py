"""PostgreSQL and Redis readiness checks."""

import asyncio

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from translaguard.application.health import ReadinessReport

_PROBE_TIMEOUT_SECONDS = 2.0


class InfrastructureReadinessProbe:
    """Check PostgreSQL and Redis using short, bounded operations."""

    def __init__(self, *, database_url: str, redis_url: str) -> None:
        self._engine: AsyncEngine = create_async_engine(
            database_url,
            connect_args={"timeout": _PROBE_TIMEOUT_SECONDS},
            pool_pre_ping=True,
            pool_timeout=_PROBE_TIMEOUT_SECONDS,
        )
        self._redis: Redis = Redis.from_url(
            redis_url,
            socket_connect_timeout=_PROBE_TIMEOUT_SECONDS,
            socket_timeout=_PROBE_TIMEOUT_SECONDS,
            decode_responses=True,
        )

    async def check(self) -> ReadinessReport:
        postgres_available, redis_available = await asyncio.gather(
            self._check_postgres(),
            self._check_redis(),
        )
        return ReadinessReport(
            postgres_available=postgres_available,
            redis_available=redis_available,
        )

    async def close(self) -> None:
        """Release connection pools when the application shuts down."""

        await asyncio.gather(
            self._engine.dispose(),
            self._redis.aclose(),
            return_exceptions=True,
        )

    async def _check_postgres(self) -> bool:
        try:
            async with asyncio.timeout(_PROBE_TIMEOUT_SECONDS):
                async with self._engine.connect() as connection:
                    result = await connection.execute(text("SELECT 1"))
                    return result.scalar_one() == 1
        except (SQLAlchemyError, OSError, TimeoutError):
            return False

    async def _check_redis(self) -> bool:
        try:
            async with asyncio.timeout(_PROBE_TIMEOUT_SECONDS):
                return bool(await self._redis.ping())
        except (RedisError, OSError, TimeoutError):
            return False
