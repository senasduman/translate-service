"""Application composition root."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI

from translaguard.infrastructure.logging_config import configure_structured_logging
from translaguard.infrastructure.readiness_probe import InfrastructureReadinessProbe
from translaguard.infrastructure.settings import Settings
from translaguard.presentation.http.app import create_http_app


def create_app(settings: Settings | None = None) -> FastAPI:
    """Resolve configuration and assemble the deployable ASGI application."""

    resolved_settings = settings or Settings()
    configure_structured_logging(resolved_settings.log_level)

    readiness_probe = InfrastructureReadinessProbe(
        database_url=resolved_settings.database_url.get_secret_value(),
        redis_url=resolved_settings.redis_url.get_secret_value(),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await readiness_probe.close()

    return create_http_app(
        app_name=resolved_settings.app_name,
        app_version=version("translaguard"),
        readiness_probe=readiness_probe,
        lifespan=lifespan,
    )
