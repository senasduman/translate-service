from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI

from translaguard.application.authentication import (
    AuthenticatedUser,
    Authentication,
    AuthSession,
    RotatedSession,
)
from translaguard.domain.authentication import (
    AccessTokenClaims,
    AccessTokenInvalid,
    AuthStorageUnavailable,
    BotVerificationFailed,
    InvalidCredentials,
    User,
    Username,
    UserStatus,
)
from translaguard.presentation.http.app import create_http_app
from translaguard.presentation.http.auth.routes import AuthCookies

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)
COOKIES = AuthCookies(name="refresh", secure=True, max_age=3600)
USER = User(
    id=uuid4(),
    username=Username("test.user"),
    password_hash="hashed-password",
    status=UserStatus.ACTIVE,
    created_at=NOW,
    updated_at=NOW,
)
CLAIMS = AccessTokenClaims(
    user_id=USER.id,
    jti=uuid4(),
    issued_at=NOW,
    not_before=NOW,
    expires_at=NOW + timedelta(minutes=15),
)
AUTH_SESSION = AuthSession(
    user=USER,
    access_token="access-token",
    access_expires_in_seconds=900,
    refresh_token="new-refresh-token",
    refresh_expires_at=NOW + timedelta(days=30),
)
ROTATED_SESSION = RotatedSession(
    access_token="rotated-access-token",
    access_expires_in_seconds=900,
    refresh_token="rotated-refresh-token",
    refresh_expires_at=NOW + timedelta(days=30),
)
AUTHENTICATED_USER = AuthenticatedUser(user=USER, claims=CLAIMS)


class FakeRegister:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls: list[dict[str, object]] = []

    async def execute(
        self,
        *,
        username: str,
        password: str,
        turnstile_token: str,
        remote_ip: str | None,
    ) -> AuthSession:
        self.calls.append(
            {
                "username": username,
                "password": password,
                "turnstile_token": turnstile_token,
                "remote_ip": remote_ip,
            }
        )
        if self.error is not None:
            raise self.error
        return AUTH_SESSION


class FakeLogin:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls: list[dict[str, object]] = []

    async def execute(self, *, username: str, password: str) -> AuthSession:
        self.calls.append({"username": username, "password": password})
        if self.error is not None:
            raise self.error
        return AUTH_SESSION


class FakeRotate:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.calls: list[str] = []

    async def execute(self, *, refresh_token: str) -> RotatedSession:
        self.calls.append(refresh_token)
        if self.error is not None:
            raise self.error
        return ROTATED_SESSION


class FakeLogout:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def execute(
        self,
        *,
        user_id: object,
        jti: object,
        access_expires_at: datetime,
        refresh_token: str | None,
    ) -> None:
        self.calls.append(
            {
                "user_id": user_id,
                "jti": jti,
                "access_expires_at": access_expires_at,
                "refresh_token": refresh_token,
            }
        )


class FakeAuthenticate:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def execute(self, *, access_token: str) -> AuthenticatedUser:
        self.calls.append(access_token)
        if access_token != "valid-access":
            raise AccessTokenInvalid
        return AUTHENTICATED_USER


class HttpHarness:
    def __init__(self) -> None:
        self.register = FakeRegister()
        self.login = FakeLogin()
        self.rotate = FakeRotate()
        self.logout = FakeLogout()
        self.authenticate = FakeAuthenticate()

    def app(self, cookies: AuthCookies = COOKIES) -> FastAPI:
        authentication = Authentication(
            register=self.register,  # type: ignore[arg-type]
            login=self.login,  # type: ignore[arg-type]
            rotate=self.rotate,  # type: ignore[arg-type]
            logout=self.logout,  # type: ignore[arg-type]
            authenticate=self.authenticate,  # type: ignore[arg-type]
        )
        return create_http_app(
            app_name="TranslaGuard Test",
            app_version="test",
            authentication=authentication,
            auth_cookies=cookies,
        )


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://testserver",
    )


async def test_register_returns_credentials_and_hardened_cookie() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        response = await http.post(
            "/api/v1/auth/register",
            json={
                "username": "Test.User",
                "password": "correct horse battery staple",
                "turnstile_token": "turnstile-token",
            },
        )

    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["access_token"] == "access-token"
    assert response.json()["refresh_token"] == "new-refresh-token"
    assert response.json()["user"]["username"] == "test.user"
    set_cookie = response.headers["set-cookie"]
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=strict" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    assert response.cookies.get("refresh") == "new-refresh-token"
    assert harness.register.calls[0]["turnstile_token"] == "turnstile-token"


async def test_login_returns_credentials_and_maps_generic_failure() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        success = await http.post(
            "/api/v1/auth/login",
            json={
                "username": "test.user",
                "password": "correct horse battery staple",
            },
        )

        harness.login.error = InvalidCredentials()
        failure = await http.post(
            "/api/v1/auth/login",
            json={"username": "test.user", "password": "wrong"},
        )

    assert success.status_code == 200
    assert failure.status_code == 401
    assert failure.headers["content-type"].startswith("application/problem+json")
    assert failure.headers["www-authenticate"] == 'Bearer realm="translaguard"'
    assert failure.json()["code"] == "AUTH_INVALID_CREDENTIALS"
    assert failure.json()["detail"] == "Invalid username or password."
    assert failure.json()["request_id"]


async def test_refresh_prefers_cookie_and_rotates_it() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        http.cookies.set("refresh", "cookie-refresh-token")
        response = await http.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "body-refresh-token"},
        )

    assert response.status_code == 200
    assert response.json()["refresh_token"] == "rotated-refresh-token"
    assert response.cookies.get("refresh") == "rotated-refresh-token"
    assert harness.rotate.calls == ["cookie-refresh-token"]


async def test_refresh_accepts_body_token_for_non_browser_clients() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        response = await http.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "body-refresh-token"},
        )

    assert response.status_code == 200
    assert harness.rotate.calls == ["body-refresh-token"]


async def test_refresh_requires_a_token() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        response = await http.post("/api/v1/auth/refresh")

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_REFRESH_REQUIRED"


async def test_logout_revokes_and_clears_cookie() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        http.cookies.set("refresh", "cookie-refresh-token")
        response = await http.post(
            "/api/v1/auth/logout",
            headers={"Authorization": "Bearer valid-access"},
        )

    assert response.status_code == 204
    assert response.headers["set-cookie"].find("Max-Age=0") >= 0
    assert harness.logout.calls[0]["jti"] == CLAIMS.jti
    assert harness.logout.calls[0]["refresh_token"] == "cookie-refresh-token"


async def test_me_requires_bearer_and_returns_current_user() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        success = await http.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer valid-access"},
        )
        failure = await http.get("/api/v1/auth/me")

    assert success.status_code == 200
    assert success.headers["cache-control"] == "no-store"
    assert success.json()["id"] == str(USER.id)
    assert success.json()["username"] == "test.user"
    assert failure.status_code == 401
    assert failure.headers["www-authenticate"] == 'Bearer realm="translaguard"'
    assert failure.json()["code"] == "AUTH_TOKEN_INVALID"


async def test_validation_problem_does_not_echo_password_or_input() -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        response = await http.post(
            "/api/v1/auth/register",
            json={
                "username": "ab",
                "password": "secret-password-value",
                "turnstile_token": "token",
                "unexpected": "secret-extra-value",
            },
        )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "REQUEST_VALIDATION_FAILED"
    assert "secret-password-value" not in response.text
    assert "secret-extra-value" not in response.text
    assert response.json()["errors"]


async def test_bot_and_storage_failures_map_to_stable_problems() -> None:
    harness = HttpHarness()
    payload = {
        "username": "test.user",
        "password": "correct horse battery staple",
        "turnstile_token": "token",
    }
    async with client(harness.app()) as http:
        harness.register.error = BotVerificationFailed()
        bot_failure = await http.post("/api/v1/auth/register", json=payload)

        harness.register.error = AuthStorageUnavailable()
        storage_failure = await http.post("/api/v1/auth/register", json=payload)

    assert bot_failure.status_code == 400
    assert bot_failure.json()["code"] == "AUTH_BOT_CHECK_FAILED"
    assert storage_failure.status_code == 503
    assert storage_failure.json()["code"] == "AUTH_STORAGE_UNAVAILABLE"


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        (
            "/api/v1/auth/register",
            {
                "username": "test.user",
                "password": "correct horse battery staple",
                "turnstile_token": "token",
            },
        ),
        (
            "/api/v1/auth/login",
            {
                "username": "test.user",
                "password": "correct horse battery staple",
            },
        ),
    ],
)
async def test_auth_responses_are_not_cacheable(
    path: str, payload: dict[str, str]
) -> None:
    harness = HttpHarness()
    async with client(harness.app()) as http:
        response = await http.post(path, json=payload)

    assert response.headers["cache-control"] == "no-store"
