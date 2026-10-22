from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from translaguard.application.authentication import (
    AuthenticatedUser,
    Authentication,
)
from translaguard.application.translate import TranslateText
from translaguard.application.translation_usage import GetTranslationUsage
from translaguard.domain.authentication import (
    AccessTokenClaims,
    AccessTokenInvalid,
    User,
    Username,
    UserStatus,
)
from translaguard.domain.translation import (
    LanguageCode,
    ProviderTranslation,
    RateLimitInfo,
    SourceText,
    TranslationEvent,
    TranslationProviderQuotaExhausted,
    TranslationProviderUnavailable,
    TranslationRateLimited,
    TranslationUsageCounts,
)
from translaguard.infrastructure.gemini_translation_provider import (
    DisabledTranslationProvider,
)
from translaguard.presentation.http.app import create_http_app
from translaguard.presentation.http.auth.routes import AuthCookies

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)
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
AUTHENTICATED_USER = AuthenticatedUser(user=USER, claims=CLAIMS)
COOKIES = AuthCookies(name="refresh", secure=True, max_age=3600)


class FakeAuthenticate:
    async def execute(self, *, access_token: str) -> AuthenticatedUser:
        if access_token != "valid-access":
            raise AccessTokenInvalid
        return AUTHENTICATED_USER


class FakeProvider:
    provider = "gemini"
    model = "gemini-3.8-flash"

    def __init__(
        self,
        *,
        error: Exception | None = None,
        translation: str = "Merhaba",
        source_language: str = "en",
    ) -> None:
        self.error = error
        self.translation = translation
        self.source_language = source_language
        self.calls: list[dict[str, object]] = []

    async def translate(
        self,
        *,
        text: SourceText,
        source_language: LanguageCode | None,
        target_language: LanguageCode,
    ) -> ProviderTranslation:
        self.calls.append(
            {
                "text": text.value,
                "source_language": source_language,
                "target_language": target_language,
            }
        )
        if self.error is not None:
            raise self.error
        return ProviderTranslation(
            translation=self.translation,
            source_language=self.source_language,
            provider="gemini",
            model="gemini-3.8-flash",
        )


class FakeRecorder:
    def __init__(self) -> None:
        self.events: list[TranslationEvent] = []

    async def record(self, event: TranslationEvent) -> None:
        self.events.append(event)


class FakeLimiter:
    async def consume_user_request(self, *, user_id: UUID) -> RateLimitInfo:
        return RateLimitInfo(limit=30, remaining=29, reset_after_seconds=60)

    async def consume_provider_attempt(self, *, user_id: UUID) -> None:
        return None


class RejectingLimiter:
    async def consume_user_request(self, *, user_id: UUID) -> RateLimitInfo:
        raise TranslationRateLimited(
            retry_after_seconds=19,
            limit=30,
            remaining=0,
            reset_after_seconds=19,
        )

    async def consume_provider_attempt(self, *, user_id: UUID) -> None:
        raise AssertionError("provider budget must not be consumed")


class FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 10, 22, 15, 30, tzinfo=UTC)


class FakeUsageRepository:
    async def record(self, event: TranslationEvent) -> None:
        return None

    async def summarize(
        self,
        *,
        user_id: UUID,
        start: datetime,
        end: datetime,
    ) -> TranslationUsageCounts:
        assert user_id == USER.id
        assert start.date().isoformat() == "2026-10-22"
        assert end.date().isoformat() == "2026-10-23"
        return TranslationUsageCounts(
            requests=4,
            cache_hits=2,
            provider_attempts=3,
            input_characters=20,
            output_characters=24,
            input_tokens=30,
            output_tokens=12,
        )


def build_app(
    provider: FakeProvider | DisabledTranslationProvider,
    *,
    limiter: FakeLimiter | RejectingLimiter | None = None,
    usage: GetTranslationUsage | None = None,
) -> FastAPI:
    authentication = Authentication(
        register=None,  # type: ignore[arg-type]
        login=None,  # type: ignore[arg-type]
        rotate=None,  # type: ignore[arg-type]
        logout=None,  # type: ignore[arg-type]
        authenticate=FakeAuthenticate(),  # type: ignore[arg-type]
    )
    return create_http_app(
        app_name="TranslaGuard Test",
        app_version="test",
        authentication=authentication,
        auth_cookies=COOKIES,
        translation=TranslateText(
            provider=provider,
            events=FakeRecorder(),
            limiter=limiter,  # type: ignore[arg-type]
        ),
        usage=usage,
    )


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://testserver",
    )


async def test_translates_for_authenticated_user_and_is_not_cacheable() -> None:
    provider = FakeProvider()
    async with client(build_app(provider)) as http:
        response = await http.post(
            "/api/v1/translations",
            headers={"Authorization": "Bearer valid-access"},
            json={
                "text": "Hello",
                "source_language": "auto",
                "target_language": "tr",
            },
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["translation"] == "Merhaba"
    assert body["source_language"] == "en"
    assert body["target_language"] == "tr"
    assert body["provider"] == "gemini"
    assert body["model"] == "gemini-3.8-flash"
    assert body["cached"] is False
    assert body["latency_ms"] >= 0
    assert provider.calls[0]["source_language"] is None


async def test_translation_requires_authentication() -> None:
    provider = FakeProvider()
    async with client(build_app(provider)) as http:
        response = await http.post(
            "/api/v1/translations",
            json={"text": "Hello", "source_language": "en", "target_language": "tr"},
        )

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_TOKEN_INVALID"
    assert provider.calls == []


async def test_provider_failure_is_a_sanitized_problem() -> None:
    provider = FakeProvider(error=TranslationProviderUnavailable())
    async with client(build_app(provider)) as http:
        response = await http.post(
            "/api/v1/translations",
            headers={"Authorization": "Bearer valid-access"},
            json={
                "text": "secret source text",
                "source_language": "en",
                "target_language": "tr",
            },
        )

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "TRANSLATION_PROVIDER_UNAVAILABLE"
    assert "secret source text" not in response.text


async def test_provider_quota_failure_has_a_specific_problem_code() -> None:
    provider = FakeProvider(error=TranslationProviderQuotaExhausted())
    async with client(build_app(provider)) as http:
        response = await http.post(
            "/api/v1/translations",
            headers={"Authorization": "Bearer valid-access"},
            json={
                "text": "secret source text",
                "source_language": "en",
                "target_language": "tr",
            },
        )

    assert response.status_code == 503
    assert response.json()["code"] == "TRANSLATION_PROVIDER_QUOTA_EXHAUSTED"
    assert "secret source text" not in response.text
    assert len(provider.calls) == 1


async def test_disabled_provider_is_a_stable_problem() -> None:
    async with client(build_app(DisabledTranslationProvider())) as http:
        response = await http.post(
            "/api/v1/translations",
            headers={"Authorization": "Bearer valid-access"},
            json={"text": "Hello", "source_language": "en", "target_language": "tr"},
        )

    assert response.status_code == 503
    assert response.json()["code"] == "TRANSLATION_UNAVAILABLE"


@pytest.mark.parametrize(
    "payload",
    [
        {"text": "   ", "source_language": "en", "target_language": "tr"},
        {"text": "Hello", "source_language": "xx", "target_language": "tr"},
        {"text": "Hello", "source_language": "en", "target_language": "xx"},
        {"text": "Hello", "source_language": "en", "target_language": "en"},
        {
            "text": "secret source text",
            "source_language": "en",
            "target_language": "tr",
            "unexpected": "secret-extra-value",
        },
    ],
)
async def test_invalid_requests_do_not_echo_text_or_reach_provider(
    payload: dict[str, str],
) -> None:
    provider = FakeProvider()
    async with client(build_app(provider)) as http:
        response = await http.post(
            "/api/v1/translations",
            headers={"Authorization": "Bearer valid-access"},
            json=payload,
        )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert "secret source text" not in response.text
    assert "secret-extra-value" not in response.text
    assert provider.calls == []


async def test_language_list_is_versioned_and_public() -> None:
    async with client(build_app(FakeProvider())) as http:
        response = await http.get("/api/v1/languages")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=86400"
    body = response.json()
    assert body["version"] == "languages-v1"
    assert body["auto_detect"] is True
    assert len(body["languages"]) == 33
    assert {"code": "en", "name": "English"} in body["languages"]
    assert {"code": "tr", "name": "Turkish"} in body["languages"]


async def test_successful_translation_returns_rate_limit_headers() -> None:
    provider = FakeProvider()
    async with client(build_app(provider, limiter=FakeLimiter())) as http:
        response = await http.post(
            "/api/v1/translations",
            headers={"Authorization": "Bearer valid-access"},
            json={"text": "Hello", "source_language": "en", "target_language": "tr"},
        )

    assert response.status_code == 200
    assert response.headers["X-RateLimit-Limit"] == "30"
    assert response.headers["X-RateLimit-Remaining"] == "29"
    assert response.headers["X-RateLimit-Reset"] == "60"


async def test_rate_limit_returns_retry_after_and_headers() -> None:
    provider = FakeProvider()
    async with client(build_app(provider, limiter=RejectingLimiter())) as http:
        response = await http.post(
            "/api/v1/translations",
            headers={"Authorization": "Bearer valid-access"},
            json={
                "text": "secret source text",
                "source_language": "en",
                "target_language": "tr",
            },
        )

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "19"
    assert response.headers["X-RateLimit-Limit"] == "30"
    assert response.headers["X-RateLimit-Remaining"] == "0"
    assert response.headers["X-RateLimit-Reset"] == "19"
    assert response.json()["code"] == "TRANSLATION_RATE_LIMITED"
    assert "secret source text" not in response.text
    assert provider.calls == []


async def test_usage_endpoint_returns_metadata_only_summary() -> None:
    usage = GetTranslationUsage(
        repository=FakeUsageRepository(),  # type: ignore[arg-type]
        clock=FixedClock(),
    )
    async with client(build_app(FakeProvider(), usage=usage)) as http:
        response = await http.get(
            "/api/v1/usage",
            headers={"Authorization": "Bearer valid-access"},
        )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "date": "2026-10-22",
        "requests": 4,
        "cache_hits": 2,
        "provider_attempts": 3,
        "input_characters": 20,
        "output_characters": 24,
        "input_tokens": 30,
        "output_tokens": 12,
    }


async def test_usage_endpoint_requires_authentication() -> None:
    usage = GetTranslationUsage(
        repository=FakeUsageRepository(),  # type: ignore[arg-type]
        clock=FixedClock(),
    )
    async with client(build_app(FakeProvider(), usage=usage)) as http:
        response = await http.get("/api/v1/usage")

    assert response.status_code == 401
