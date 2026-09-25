from importlib.metadata import version

from translaguard.bootstrap import create_app
from translaguard.infrastructure.settings import Settings


def test_create_app_composes_http_metadata_from_validated_settings() -> None:
    settings = Settings(
        _env_file=None,
        app_name="TranslaGuard Test",
        database_url=(
            "postgresql+asyncpg://translaguard:local-password"
            "@localhost:5432/translaguard"
        ),
        redis_url="redis://localhost:6379/0",
    )  # type: ignore[call-arg]

    app = create_app(settings)

    assert app.title == "TranslaGuard Test"
    assert app.version == version("translaguard")
    assert "/health/live" in app.openapi()["paths"]
