"""End-to-end command tests through Typer with a mocked HTTP transport."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from translaguard.cli import main as cli_main
from translaguard.cli.credentials import StoredCredential

ACCOUNT = "http://api.test"
runner = CliRunner()

LOGIN_PAYLOAD = {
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
REFRESH_PAYLOAD = {
    "access_token": "access-2",
    "token_type": "bearer",
    "expires_in": 900,
    "refresh_token": "refresh-2",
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
USAGE_PAYLOAD = {
    "date": "2026-10-27",
    "requests": 12,
    "cache_hits": 5,
    "provider_attempts": 7,
    "input_characters": 1200,
    "output_characters": 1400,
    "input_tokens": 300,
    "output_tokens": 350,
}
PROBLEM_401 = {
    "type": "about:blank",
    "title": "Unauthorized",
    "status": 401,
    "detail": "The session is no longer valid.",
    "instance": "/api/v1/auth/refresh",
    "code": "SESSION_REUSE_DETECTED",
    "request_id": "req-401",
}


@pytest.fixture
def wire(
    monkeypatch: pytest.MonkeyPatch,
    api_factory,
    store,
) -> Callable[[Callable[[httpx.Request], httpx.Response]], None]:
    def install(handler: Callable[[httpx.Request], httpx.Response]) -> None:
        api = api_factory(handler)
        monkeypatch.setattr(cli_main, "_build_client", lambda base_url: api)
        monkeypatch.setattr(cli_main, "_build_store", lambda: store)

    return install


def _authed_handler(
    translation_handler: Callable[[httpx.Request], httpx.Response],
) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(200, json=REFRESH_PAYLOAD)
        if request.url.path == "/api/v1/translations":
            return translation_handler(request)
        raise AssertionError(f"unexpected path: {request.url.path}")

    return handler


def test_login_stores_only_the_refresh_credential(wire, store) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/auth/login"
        assert json.loads(request.content) == {
            "username": "ada",
            "password": "correct horse battery",
        }
        return httpx.Response(200, json=LOGIN_PAYLOAD)

    wire(handler)
    result = runner.invoke(
        cli_main.app,
        [
            "login",
            "--username",
            "ada",
            "--password-stdin",
            "--base-url",
            ACCOUNT,
        ],
        input="correct horse battery\n",
    )

    assert result.exit_code == 0, result.stderr
    assert "Logged in as ada" in result.stdout
    stored = store.saved[ACCOUNT]
    assert stored.refresh_token == "refresh-1"
    assert stored.username == "ada"
    assert "access" not in stored.to_json()


def test_login_normalizes_the_account_key(wire, store) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=LOGIN_PAYLOAD)

    wire(handler)
    result = runner.invoke(
        cli_main.app,
        [
            "login",
            "--username",
            "ada",
            "--password-stdin",
            "--base-url",
            "http://api.test/api/v1/",
        ],
        input="correct horse battery\n",
    )

    assert result.exit_code == 0, result.stderr
    assert set(store.saved) == {ACCOUNT}


def test_login_rejects_empty_password(wire) -> None:
    result = runner.invoke(
        cli_main.app,
        ["login", "--username", "ada", "--password-stdin", "--base-url", ACCOUNT],
        input="\n",
    )

    assert result.exit_code == 2
    assert "Password must not be empty" in result.stderr


def test_translate_writes_only_text_to_stdout(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def translation(request: httpx.Request) -> httpx.Response:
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

    wire(_authed_handler(translation))
    result = runner.invoke(
        cli_main.app,
        ["translate", "Hello, world.", "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == "Merhaba, dünya."
    assert "en->tr" in result.stderr
    assert "cached=no" in result.stderr
    assert "remaining=29/30" in result.stderr
    assert "Merhaba" not in result.stderr
    assert store.saved[ACCOUNT].refresh_token == "refresh-2"


def test_translate_reads_stdin_when_text_is_dash(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def translation(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["text"] == "piped text"
        return httpx.Response(200, json=TRANSLATION_PAYLOAD)

    wire(_authed_handler(translation))
    result = runner.invoke(
        cli_main.app,
        ["translate", "-", "--to", "tr", "--base-url", ACCOUNT],
        input="piped text",
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == "Merhaba, dünya."
    assert "cached=no" in result.stderr


def test_translate_reads_stdin_when_text_is_omitted(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def translation(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["text"] == "piped text"
        return httpx.Response(200, json=TRANSLATION_PAYLOAD)

    wire(_authed_handler(translation))
    result = runner.invoke(
        cli_main.app,
        ["translate", "--to", "tr", "--base-url", ACCOUNT],
        input="piped text",
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == "Merhaba, dünya."


def test_translate_reads_a_utf8_file(wire, store, tmp_path: Path) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")
    source_file = tmp_path / "input.txt"
    source_file.write_text("Dosyadan metin.", encoding="utf-8")

    def translation(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["text"] == "Dosyadan metin."
        return httpx.Response(200, json=TRANSLATION_PAYLOAD)

    wire(_authed_handler(translation))
    result = runner.invoke(
        cli_main.app,
        [
            "translate",
            "--file",
            str(source_file),
            "--to",
            "tr",
            "--base-url",
            ACCOUNT,
        ],
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == "Merhaba, dünya."


def test_translate_rejects_text_and_file_together(
    wire,
    store,
    tmp_path: Path,
) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")
    source_file = tmp_path / "input.txt"
    source_file.write_text("text", encoding="utf-8")
    wire(_authed_handler(lambda request: httpx.Response(200)))

    result = runner.invoke(
        cli_main.app,
        [
            "translate",
            "inline",
            "--file",
            str(source_file),
            "--to",
            "tr",
            "--base-url",
            ACCOUNT,
        ],
    )

    assert result.exit_code == 2
    assert "either TEXT or --file" in result.stderr


def test_translate_rejects_blank_text(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")
    wire(_authed_handler(lambda request: httpx.Response(200)))

    result = runner.invoke(
        cli_main.app,
        ["translate", "   ", "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 2
    assert "non-whitespace" in result.stderr


def test_translate_rejects_text_over_the_api_limit(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")
    wire(_authed_handler(lambda request: httpx.Response(200)))

    result = runner.invoke(
        cli_main.app,
        ["translate", "x" * 5001, "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 2
    assert "5000" in result.stderr


def test_translate_json_mode_is_machine_readable(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def translation(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=TRANSLATION_PAYLOAD,
            headers={
                "X-RateLimit-Limit": "30",
                "X-RateLimit-Remaining": "29",
                "X-RateLimit-Reset": "42",
            },
        )

    wire(_authed_handler(translation))
    result = runner.invoke(
        cli_main.app,
        [
            "translate",
            "Hello, world.",
            "--to",
            "tr",
            "--json",
            "--base-url",
            ACCOUNT,
        ],
    )

    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["translation"] == "Merhaba, dünya."
    assert payload["rate_limit"]["remaining"] == 29


def test_translate_quiet_suppresses_metadata(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")
    wire(_authed_handler(lambda request: httpx.Response(200, json=TRANSLATION_PAYLOAD)))

    result = runner.invoke(
        cli_main.app,
        [
            "translate",
            "Hello, world.",
            "--to",
            "tr",
            "--quiet",
            "--base-url",
            ACCOUNT,
        ],
    )

    assert result.exit_code == 0
    assert result.stderr == ""
    assert result.stdout.strip() == "Merhaba, dünya."


def test_translate_requires_a_stored_session(wire) -> None:
    wire(_authed_handler(lambda request: httpx.Response(200)))

    result = runner.invoke(
        cli_main.app,
        ["translate", "Hello.", "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 3
    assert "No stored session" in result.stderr
    assert "translaguard login" in result.stderr


def test_rejected_refresh_clears_the_stored_credential(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/auth/refresh"
        return httpx.Response(
            401,
            headers={"Content-Type": "application/problem+json"},
            json=PROBLEM_401,
        )

    wire(handler)
    result = runner.invoke(
        cli_main.app,
        ["translate", "Hello.", "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 3
    assert "no longer valid" in result.stderr
    assert "SESSION_REUSE_DETECTED" in result.stderr
    assert store.saved == {}


def test_rate_limit_failure_reports_retry_after(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def translation(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"Retry-After": "9"},
            json={
                "detail": "Translation rate limit reached.",
                "code": "TRANSLATION_RATE_LIMITED",
                "request_id": "req-429",
            },
        )

    wire(_authed_handler(translation))
    result = runner.invoke(
        cli_main.app,
        ["translate", "Hello.", "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 6
    assert "Retry after 9 seconds" in result.stderr
    assert "req-429" in result.stderr


def test_service_failure_has_its_own_exit_code(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(200, json=REFRESH_PAYLOAD)
        return httpx.Response(503, json={"detail": "Redis is unavailable."})

    wire(handler)
    result = runner.invoke(
        cli_main.app,
        ["translate", "Hello.", "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 7


def test_network_failure_has_its_own_exit_code(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    wire(handler)
    result = runner.invoke(
        cli_main.app,
        ["translate", "Hello.", "--to", "tr", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 5
    assert "Cannot reach" in result.stderr


def test_invalid_base_url_is_a_usage_error() -> None:
    result = runner.invoke(
        cli_main.app,
        ["translate", "Hello.", "--to", "tr", "--base-url", "ftp://api.test"],
    )

    assert result.exit_code == 2
    assert "not a valid API base URL" in result.stderr


def test_languages_prints_codes_and_a_stderr_footer(wire) -> None:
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
        return httpx.Response(200, json=payload)

    wire(handler)
    result = runner.invoke(
        cli_main.app,
        ["languages", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout.splitlines() == ["en  English", "tr  Turkish"]
    assert "2 languages (languages-v1)" in result.stderr


def test_languages_json_mode_reprints_the_api_body(wire) -> None:
    payload = {
        "version": "languages-v1",
        "auto_detect": True,
        "languages": [{"code": "tr", "name": "Turkish"}],
    }

    wire(lambda request: httpx.Response(200, json=payload))
    result = runner.invoke(
        cli_main.app,
        ["languages", "--json", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout) == payload


def test_usage_prints_metadata_counters(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(200, json=REFRESH_PAYLOAD)
        assert request.url.path == "/api/v1/usage"
        assert request.headers["Authorization"] == "Bearer access-2"
        return httpx.Response(200, json=USAGE_PAYLOAD)

    wire(handler)
    result = runner.invoke(cli_main.app, ["usage", "--base-url", ACCOUNT])

    assert result.exit_code == 0, result.stderr
    assert "2026-10-27" in result.stdout
    assert "provider attempts  7" in result.stdout


def test_usage_json_mode_reprints_the_api_body(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(200, json=REFRESH_PAYLOAD)
        return httpx.Response(200, json=USAGE_PAYLOAD)

    wire(handler)
    result = runner.invoke(
        cli_main.app,
        ["usage", "--json", "--base-url", ACCOUNT],
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout) == USAGE_PAYLOAD


def test_logout_revokes_the_session_and_deletes_the_credential(
    wire,
    store,
) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(200, json=REFRESH_PAYLOAD)
        assert request.url.path == "/api/v1/auth/logout"
        assert request.headers["Authorization"] == "Bearer access-2"
        assert json.loads(request.content) == {"refresh_token": "refresh-2"}
        return httpx.Response(204)

    wire(handler)
    result = runner.invoke(cli_main.app, ["logout", "--base-url", ACCOUNT])

    assert result.exit_code == 0, result.stderr
    assert "Logged out" in result.stdout
    assert store.saved == {}


def test_logout_without_a_session_is_a_no_op(wire, store) -> None:
    # Install the in-memory credential store even though this command should
    # make no HTTP request. Without this, the test falls through to the OS keyring.
    wire(lambda request: httpx.Response(500))
    result = runner.invoke(cli_main.app, ["logout", "--base-url", ACCOUNT])

    assert result.exit_code == 0
    assert "nothing to do" in result.stderr
    assert store.saved == {}


def test_logout_with_an_expired_session_cleans_up_locally(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            headers={"Content-Type": "application/problem+json"},
            json=PROBLEM_401,
        )

    wire(handler)
    result = runner.invoke(cli_main.app, ["logout", "--base-url", ACCOUNT])

    assert result.exit_code == 0
    assert "already expired" in result.stderr
    assert store.saved == {}


def test_logout_network_failure_keeps_local_credentials(wire, store) -> None:
    store.saved[ACCOUNT] = StoredCredential("refresh-1", "ada")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    wire(handler)
    result = runner.invoke(cli_main.app, ["logout", "--base-url", ACCOUNT])

    assert result.exit_code == 5
    assert store.saved[ACCOUNT].refresh_token == "refresh-1"
