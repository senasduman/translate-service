"""Application contract for checking required infrastructure readiness."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    """Dependency availability without exposing driver error details."""

    postgres_available: bool
    redis_available: bool

    @property
    def is_ready(self) -> bool:
        return self.postgres_available and self.redis_available


class ReadinessProbe(Protocol):
    """Port used by the HTTP layer to request an infrastructure health check."""

    async def check(self) -> ReadinessReport:
        """Check each required dependency and return its availability."""
