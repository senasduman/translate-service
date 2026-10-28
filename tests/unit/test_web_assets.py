from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from translaguard.presentation.http.app import create_http_app


def build_app(dist: Path) -> FastAPI:
    return create_http_app(
        app_name="TranslaGuard Test",
        app_version="test",
        web_dist_path=dist,
    )


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://testserver",
    )


@pytest.fixture
def web_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><title>TranslaGuard test</title>",
        encoding="utf-8",
    )
    (dist / "favicon.svg").write_text("<svg></svg>", encoding="utf-8")
    (assets / "app-abc123.js").write_text("console.log('web')", encoding="utf-8")
    return dist


async def test_web_index_is_served_with_security_headers(web_dist: Path) -> None:
    async with client(build_app(web_dist)) as http:
        response = await http.get("/")

    assert response.status_code == 200
    assert "TranslaGuard test" in response.text
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert (
        "https://challenges.cloudflare.com"
        in response.headers["content-security-policy"]
    )
    assert "strict-transport-security" in response.headers


async def test_spa_fallback_and_hashed_assets(web_dist: Path) -> None:
    async with client(build_app(web_dist)) as http:
        fallback = await http.get("/translator/history")
        asset = await http.get("/assets/app-abc123.js")
        favicon = await http.get("/favicon.svg")

    assert fallback.status_code == 200
    assert "TranslaGuard test" in fallback.text
    assert asset.status_code == 200
    assert asset.text == "console.log('web')"
    assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert favicon.status_code == 200


async def test_unknown_api_paths_do_not_fall_back_to_the_spa(web_dist: Path) -> None:
    async with client(build_app(web_dist)) as http:
        nested = await http.get("/api/v1/not-a-route")
        bare = await http.get("/api")
        health = await http.get("/health")
        schema = await http.get("/openapi.json/not-a-route")

    assert nested.status_code == 404
    assert bare.status_code == 404
    assert health.status_code == 404
    assert schema.status_code == 404


async def test_docs_remain_available_without_a_csp_override(web_dist: Path) -> None:
    async with client(build_app(web_dist)) as http:
        response = await http.get("/docs")

    assert response.status_code == 200
    assert "content-security-policy" not in response.headers
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "TranslaGuard Test · API reference" in response.text
    assert "/docs/assets/docs.css" in response.text
    assert 'id="swagger-ui"' in response.text
    assert 'href="/cli"' in response.text


async def test_cli_guide_is_served_with_security_headers(web_dist: Path) -> None:
    async with client(build_app(web_dist)) as http:
        response = await http.get("/cli")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "TranslaGuard Test · CLI guide" in response.text
    assert "/cli/assets/cli.css" in response.text
    assert "/cli/assets/cli.js" in response.text
    assert "data-copy=" in response.text
    assert 'id="step-01"' in response.text
    assert 'href="/docs"' in response.text


async def test_cli_guide_assets_are_served_locally(web_dist: Path) -> None:
    async with client(build_app(web_dist)) as http:
        stylesheet = await http.get("/cli/assets/cli.css")
        script = await http.get("/cli/assets/cli.js")
        missing = await http.get("/cli/assets/not-there.js")

    assert stylesheet.status_code == 200
    assert stylesheet.headers["content-type"].startswith("text/css")
    assert ".cli-step" in stylesheet.text
    assert stylesheet.headers["cache-control"] == "no-cache"
    assert script.status_code == 200
    assert script.headers["content-type"].startswith("text/javascript")
    assert "navigator.clipboard" in script.text
    assert script.headers["cache-control"] == "no-cache"
    assert missing.status_code == 404


async def test_docs_assets_are_served_locally(web_dist: Path) -> None:
    async with client(build_app(web_dist)) as http:
        stylesheet = await http.get("/docs/assets/docs.css")
        font = await http.get("/docs/assets/vt323-400-normal-latin.woff2")
        missing = await http.get("/docs/assets/not-there.woff2")

    assert stylesheet.status_code == 200
    assert stylesheet.headers["content-type"].startswith("text/css")
    assert "@font-face" in stylesheet.text
    assert stylesheet.headers["cache-control"] == "no-cache"
    assert font.status_code == 200
    assert font.headers["content-type"] == "font/woff2"
    assert font.headers["cache-control"] == ("public, max-age=31536000, immutable")
    assert len(font.content) > 1_000
    assert missing.status_code == 404


def test_missing_web_distribution_fails_fast(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="web distribution is missing"):
        build_app(tmp_path / "missing")
