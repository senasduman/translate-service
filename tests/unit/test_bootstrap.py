from importlib.metadata import version

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from translaguard.bootstrap import create_app
from translaguard.infrastructure.settings import Settings


def _test_key_pair() -> tuple[str, str]:
    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return private_pem, public_pem


TEST_PRIVATE_KEY, TEST_PUBLIC_KEY = _test_key_pair()


def test_create_app_composes_http_metadata_from_validated_settings() -> None:
    settings = Settings(
        _env_file=None,
        app_name="TranslaGuard Test",
        database_url=(
            "postgresql+asyncpg://translaguard:local-password"
            "@localhost:5432/translaguard"
        ),
        redis_url="redis://localhost:6379/0",
        jwt_private_key=TEST_PRIVATE_KEY,
        jwt_public_key=TEST_PUBLIC_KEY,
        turnstile_enabled=False,
    )  # type: ignore[call-arg]

    app = create_app(settings)

    assert app.title == "TranslaGuard Test"
    assert app.version == version("translaguard")
    paths = app.openapi()["paths"]
    assert "/health/live" in paths
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/translations" in paths
    assert "/api/v1/languages" in paths
