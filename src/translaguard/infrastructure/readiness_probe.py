"""PostgreSQL and Redis readiness checks."""

import asyncio

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from translaguard.application.health import ReadinessReport

_PROBE_TIMEOUT_SECONDS = 2.0


class InfrastructureReadinessProbe:
    """Check PostgreSQL and Redis using short, bounded operations."""

    def __init__(self, *, engine: AsyncEngine, redis: Redis) -> None:
        self._engine = engine
        self._redis = redis

    async def check(self) -> ReadinessReport:
        postgres_available, redis_available = await asyncio.gather(
            self._check_postgres(),
            self._check_redis(),
        )
        return ReadinessReport(
            postgres_available=postgres_available,
            redis_available=redis_available,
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
