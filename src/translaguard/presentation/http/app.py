"""FastAPI application factory for the HTTP presentation layer."""

from fastapi import FastAPI
from starlette.types import Lifespan

from translaguard.application.health import ReadinessProbe
from translaguard.presentation.http.middleware import RequestContextMiddleware
from translaguard.presentation.http.routes.health import router as health_router


def create_http_app(
    *,
    app_name: str,
    app_version: str,
    readiness_probe: ReadinessProbe | None = None,
    lifespan: Lifespan[FastAPI] | None = None,
) -> FastAPI:
    """Create an isolated HTTP application from explicit public metadata."""

    app = FastAPI(
        title=app_name,
        version=app_version,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.readiness_probe = readiness_probe
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health_router)
    return app
