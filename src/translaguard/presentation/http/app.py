"""FastAPI application factory for the HTTP presentation layer."""

from pathlib import Path

from fastapi import FastAPI
from starlette.types import Lifespan

from translaguard.application.authentication import Authentication
from translaguard.application.health import ReadinessProbe
from translaguard.application.translate import TranslateText
from translaguard.application.translation_usage import GetTranslationUsage
from translaguard.presentation.http.auth.routes import AuthCookies
from translaguard.presentation.http.auth.routes import router as auth_router
from translaguard.presentation.http.cli_guide import install_cli_guide
from translaguard.presentation.http.docs import install_api_docs
from translaguard.presentation.http.errors import install_error_handlers
from translaguard.presentation.http.middleware import (
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from translaguard.presentation.http.routes.health import router as health_router
from translaguard.presentation.http.translation.routes import (
    router as translation_router,
)
from translaguard.presentation.http.web import install_web_assets


def create_http_app(
    *,
    app_name: str,
    app_version: str,
    readiness_probe: ReadinessProbe | None = None,
    lifespan: Lifespan[FastAPI] | None = None,
    authentication: Authentication | None = None,
    auth_cookies: AuthCookies | None = None,
    translation: TranslateText | None = None,
    usage: GetTranslationUsage | None = None,
    web_dist_path: Path | None = None,
) -> FastAPI:
    """Create an isolated HTTP application from explicit public metadata."""

    if (authentication is None) != (auth_cookies is None):
        raise ValueError("authentication and auth_cookies must be provided together")

    app = FastAPI(
        title=app_name,
        version=app_version,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.readiness_probe = readiness_probe
    app.state.authentication = authentication
    app.state.auth_cookies = auth_cookies
    app.state.translation = translation
    app.state.usage = usage
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    install_error_handlers(app)
    app.include_router(health_router)
    if authentication is not None:
        app.include_router(auth_router)
    if authentication is not None and translation is not None:
        app.include_router(translation_router)
    install_api_docs(app, app_name=app_name, app_version=app_version)
    install_cli_guide(app, app_name=app_name, app_version=app_version)
    if web_dist_path is not None:
        install_web_assets(app, web_dist_path)
    return app
