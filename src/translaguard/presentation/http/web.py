"""Serve the compiled React application from the API origin."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

_SPA_EXCLUDED_PREFIXES = (
    "api/",
    "health/",
    "docs/",
    "cli/",
    "redoc/",
    "openapi.json/",
)
_SPA_EXCLUDED_PATHS = frozenset(
    {"api", "health", "docs", "cli", "redoc", "openapi.json"}
)


class ImmutableStaticFiles(StaticFiles):
    """Serve Vite's content-hashed assets with a long-lived cache policy."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers.setdefault(
            "Cache-Control",
            "public, max-age=31536000, immutable",
        )
        return response


def install_web_assets(app: FastAPI, dist_path: Path) -> None:
    """Mount static assets and add a guarded SPA history fallback."""

    root = dist_path.expanduser().resolve()
    index = root / "index.html"
    if not index.is_file():
        raise RuntimeError(f"web distribution is missing {index}")

    assets = root / "assets"
    if assets.is_dir():
        app.mount(
            "/assets",
            ImmutableStaticFiles(directory=assets),
            name="web-assets",
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> FileResponse:
        path = full_path.strip("/")
        if path.startswith(_SPA_EXCLUDED_PREFIXES) or path in _SPA_EXCLUDED_PATHS:
            raise HTTPException(status_code=404)

        if path:
            candidate = (root / path).resolve()
            if root not in candidate.parents:
                raise HTTPException(status_code=404)
            if candidate.is_file():
                response = FileResponse(candidate)
                response.headers["Cache-Control"] = "no-cache"
                return response

        return FileResponse(index, headers={"Cache-Control": "no-cache"})
