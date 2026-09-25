import pytest
from httpx import ASGITransport, AsyncClient

from translaguard.presentation.http.app import create_http_app


def build_transport() -> ASGITransport:
    app = create_http_app(app_name="TranslaGuard Test", app_version="test")
    return ASGITransport(app=app)


@pytest.mark.asyncio
async def test_liveness_returns_a_minimal_success_response() -> None:
    async with AsyncClient(
        transport=build_transport(),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_openapi_documents_the_liveness_endpoint() -> None:
    async with AsyncClient(
        transport=build_transport(),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/openapi.json")

    assert response.status_code == 200
    assert "/health/live" in response.json()["paths"]
