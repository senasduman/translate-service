"""HTTP client contract tests for the CLI."""

from __future__ import annotations

import json

import httpx
import pytest

from translaguard.cli.errors import CliError, ExitCode

AUTH_PAYLOAD = {
    "access_token": "access-1",
    "token_type": "bearer",
    "expires_in": 900,
    "refresh_token": "refresh-1",
    "user": {
        "id": "4b9f1f9e-0f3c-4a0e-8a7e-1f3b0c9d2e11",
        "username": "ada",
        "created_at": "2026-10-01T10:00:00Z",
    },
}

TRANSLATION_PAYLOAD = {
    "id": "8d1d6f1e-5d2a-4f0d-9f33-0f9a1c2b3d44",
    "translation": "Merhaba, dünya.",
    "source_language": "en",
    "target_language": "tr",
    "provider": "gemini",
    "model": "gemini-3.8-flash",
    "cached": False,
    "latency_ms": 812,
}


def test_login_sends_credentials_and_parses_session(
    api_factory,
) -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json=AUTH_PAYLOAD)

    client = api_factory(handler)
    session = client.login(username="ada", password="correct horse battery")

    assert captured["path"] == "/api/v1/auth/login"
    assert captured["body"] == {
        "username": "ada",
        "password": "correct horse battery",
    }
    assert session.access_token == "access-1"
    assert session.refresh_token == "refresh-1"
    assert session.expires_in == 900
    assert session.user is not None
    assert session.user.username == "ada"


def test_refresh_does_not_require_a_user_object(api_factory) -> None:
    payload = {
        "access_token": "access-2",
        "token_type": "bearer",
        "expires_in": 900,
        "refresh_token": "refresh-2",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/auth/refresh"
        assert json.loads(request.content) == {"refresh_token": "refresh-1"}
        return httpx.Response(200, json=payload)

    session = api_factory(handler).refresh("refresh-1")

    assert session.access_token == "access-2"
    assert session.refresh_token == "refresh-2"
    assert session.user is None


def test_translate_sends_bearer_token_and_reads_rate_limit(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/translations"
        assert request.headers["Authorization"] == "Bearer access-2"
        assert json.loads(request.content) == {
            "text": "Hello, world.",
            "source_language": "auto",
            "target_language": "tr",
        }
        return httpx.Response(
            200,
            json=TRANSLATION_PAYLOAD,
            headers={
                "X-RateLimit-Limit": "30",
                "X-RateLimit-Remaining": "29",
                "X-RateLimit-Reset": "42",
            },
        )

    outcome = api_factory(handler).translate(
        "access-2",
        text="Hello, world.",
        source_language="auto",
        target_language="tr",
    )

    assert outcome.translation.text == "Merhaba, dünya."
    assert outcome.translation.cached is False
    assert outcome.translation.latency_ms == 812
    assert outcome.rate_limit is not None
    assert outcome.rate_limit.remaining == 29
    assert outcome.as_json()["rate_limit"] == {
        "limit": 30,
        "remaining": 29,
        "reset_after_seconds": 42,
    }


def test_translate_without_rate_limit_headers(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=TRANSLATION_PAYLOAD)

    outcome = api_factory(handler).translate(
        "access-2",
        text="Hello, world.",
        source_language="en",
        target_language="tr",
    )

    assert outcome.rate_limit is None
    assert "rate_limit" not in outcome.as_json()


def test_logout_posts_refresh_token_with_access_bearer(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/auth/logout"
        assert request.headers["Authorization"] == "Bearer access-2"
        assert json.loads(request.content) == {"refresh_token": "refresh-2"}
        return httpx.Response(204)

    api_factory(handler).logout(access_token="access-2", refresh_token="refresh-2")


def test_languages_parses_versioned_list(api_factory) -> None:
    payload = {
        "version": "languages-v1",
        "auto_detect": True,
        "languages": [
            {"code": "en", "name": "English"},
            {"code": "tr", "name": "Turkish"},
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/languages"
        assert "Authorization" not in request.headers
        return httpx.Response(200, json=payload)

    listing = api_factory(handler).languages()

    assert listing.version == "languages-v1"
    assert listing.auto_detect is True
    assert [language.code for language in listing.languages] == ["en", "tr"]
    assert listing.payload == payload


def test_usage_parses_metadata_only_summary(api_factory) -> None:
    payload = {
        "date": "2026-10-27",
        "requests": 12,
        "cache_hits": 5,
        "provider_attempts": 7,
        "input_characters": 1200,
        "output_characters": 1400,
        "input_tokens": 300,
        "output_tokens": 350,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/usage"
        assert request.headers["Authorization"] == "Bearer access-2"
        return httpx.Response(200, json=payload)

    summary = api_factory(handler).usage("access-2")

    assert summary.date == "2026-10-27"
    assert summary.cache_hits == 5
    assert summary.provider_attempts == 7


def test_problem_response_preserves_stable_fields(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            headers={"Content-Type": "application/problem+json"},
            json={
                "type": "about:blank",
                "title": "Unprocessable Entity",
                "status": 422,
                "detail": "Request validation failed.",
                "instance": "/api/v1/translations",
                "code": "REQUEST_VALIDATION_FAILED",
                "request_id": "req-123",
                "errors": None,
            },
        )

    with pytest.raises(CliError) as captured:
        api_factory(handler).translate(
            "access-2",
            text="x",
            source_language="auto",
            target_language="tr",
        )

    error = captured.value
    assert error.exit_code is ExitCode.REQUEST_REJECTED
    assert error.message == "Request validation failed."
    assert error.code == "REQUEST_VALIDATION_FAILED"
    assert error.request_id == "req-123"


def test_rate_limit_error_uses_retry_after(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"Retry-After": "17"},
            json={
                "detail": "Translation rate limit reached.",
                "code": "TRANSLATION_RATE_LIMITED",
                "request_id": "req-429",
            },
        )

    with pytest.raises(CliError) as captured:
        api_factory(handler).translate(
            "access-2",
            text="x",
            source_language="auto",
            target_language="tr",
        )

    assert captured.value.exit_code is ExitCode.REQUEST_REJECTED
    assert captured.value.hint == "Retry after 17 seconds."


def test_server_error_maps_to_server_exit_code(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "Redis is unavailable."})

    with pytest.raises(CliError) as captured:
        api_factory(handler).languages()

    assert captured.value.exit_code is ExitCode.SERVER


def test_network_failure_maps_to_network_exit_code(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(CliError) as captured:
        api_factory(handler).languages()

    assert captured.value.exit_code is ExitCode.NETWORK


def test_timeout_maps_to_network_exit_code(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(CliError) as captured:
        api_factory(handler).languages()

    assert captured.value.exit_code is ExitCode.NETWORK
    assert "cold-start" in (captured.value.hint or "")


def test_non_json_success_body_is_rejected(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not json</html>")

    with pytest.raises(CliError) as captured:
        api_factory(handler).languages()

    assert captured.value.exit_code is ExitCode.SERVER


def test_malformed_translation_is_rejected(api_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"translation": "Merhaba", "cached": "no"},
        )

    with pytest.raises(CliError) as captured:
        api_factory(handler).translate(
            "access-2",
            text="Hello.",
            source_language="auto",
            target_language="tr",
        )

    assert captured.value.exit_code is ExitCode.SERVER
