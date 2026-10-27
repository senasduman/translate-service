"""Thin HTTP client over the versioned TranslaGuard API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Self

import httpx

from translaguard.cli.errors import CliError, ExitCode

_API_PREFIX = "/api/v1/"
_DEFAULT_TIMEOUT_SECONDS = 90.0
_USER_AGENT = "translaguard-cli/0.1"


@dataclass(frozen=True, slots=True)
class User:
    id: str
    username: str


@dataclass(frozen=True, slots=True)
class Session:
    access_token: str
    refresh_token: str
    expires_in: int
    user: User | None = None


@dataclass(frozen=True, slots=True)
class RateLimit:
    limit: int
    remaining: int
    reset_after_seconds: int


@dataclass(frozen=True, slots=True)
class Translation:
    text: str
    source_language: str
    target_language: str
    provider: str
    model: str
    cached: bool
    latency_ms: int


@dataclass(frozen=True, slots=True)
class TranslationOutcome:
    translation: Translation
    rate_limit: RateLimit | None
    payload: dict[str, Any]

    def as_json(self) -> dict[str, Any]:
        body = dict(self.payload)
        if self.rate_limit is not None:
            body["rate_limit"] = {
                "limit": self.rate_limit.limit,
                "remaining": self.rate_limit.remaining,
                "reset_after_seconds": self.rate_limit.reset_after_seconds,
            }
        return body


@dataclass(frozen=True, slots=True)
class Language:
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class LanguageList:
    version: str
    auto_detect: bool
    languages: tuple[Language, ...]
    payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class Usage:
    date: str
    requests: int
    cache_hits: int
    provider_attempts: int
    input_characters: int
    output_characters: int
    input_tokens: int
    output_tokens: int
    payload: dict[str, Any]


class ApiClient:
    """Synchronous API client used by a single CLI invocation."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=f"{self._base_url}{_API_PREFIX}",
            timeout=timeout,
            transport=transport,
            headers={
                "Accept": "application/json",
                "User-Agent": _USER_AGENT,
            },
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def login(self, *, username: str, password: str) -> Session:
        response = self._send(
            "POST",
            "auth/login",
            json={"username": username, "password": password},
        )
        return _session_from(_json_body(response), require_user=True)

    def refresh(self, refresh_token: str) -> Session:
        response = self._send(
            "POST",
            "auth/refresh",
            json={"refresh_token": refresh_token},
        )
        return _session_from(_json_body(response), require_user=False)

    def logout(self, *, access_token: str, refresh_token: str) -> None:
        self._send(
            "POST",
            "auth/logout",
            json={"refresh_token": refresh_token},
            access_token=access_token,
        )

    def translate(
        self,
        access_token: str,
        *,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationOutcome:
        response = self._send(
            "POST",
            "translations",
            json={
                "text": text,
                "source_language": source_language,
                "target_language": target_language,
            },
            access_token=access_token,
        )
        payload = _json_body(response)
        return TranslationOutcome(
            translation=_translation_from(payload),
            rate_limit=_rate_limit_from(response.headers),
            payload=payload,
        )

    def languages(self) -> LanguageList:
        response = self._send("GET", "languages")
        payload = _json_body(response)
        version = payload.get("version")
        auto_detect = payload.get("auto_detect")
        items = payload.get("languages")
        if (
            not isinstance(version, str)
            or not isinstance(auto_detect, bool)
            or not isinstance(items, list)
        ):
            raise _unexpected_response("language list")
        languages = tuple(_language_from(item) for item in items)
        return LanguageList(
            version=version,
            auto_detect=auto_detect,
            languages=languages,
            payload=payload,
        )

    def usage(self, access_token: str) -> Usage:
        response = self._send("GET", "usage", access_token=access_token)
        payload = _json_body(response)
        contract = "usage summary"
        return Usage(
            date=_string_field(payload, "date", contract),
            requests=_int_field(payload, "requests", contract),
            cache_hits=_int_field(payload, "cache_hits", contract),
            provider_attempts=_int_field(payload, "provider_attempts", contract),
            input_characters=_int_field(payload, "input_characters", contract),
            output_characters=_int_field(payload, "output_characters", contract),
            input_tokens=_int_field(payload, "input_tokens", contract),
            output_tokens=_int_field(payload, "output_tokens", contract),
            payload=payload,
        )

    def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        access_token: str | None = None,
    ) -> httpx.Response:
        headers = (
            {"Authorization": f"Bearer {access_token}"}
            if access_token is not None
            else None
        )
        try:
            response = self._client.request(
                method,
                path,
                json=json,
                headers=headers,
            )
        except httpx.TimeoutException:
            raise CliError(
                f"The request to {self._base_url} timed out.",
                exit_code=ExitCode.NETWORK,
                hint="A free deployment can cold-start; retry in a minute.",
            ) from None
        except httpx.RequestError as error:
            raise CliError(
                f"Cannot reach {self._base_url}: {error.__class__.__name__}.",
                exit_code=ExitCode.NETWORK,
                hint="Check the base URL and your network connection.",
            ) from None

        if response.status_code >= 400:
            raise _problem_error(response)
        return response


def _problem_error(response: httpx.Response) -> CliError:
    payload: Any
    try:
        payload = response.json()
    except ValueError:
        payload = None

    code = None
    detail = None
    request_id = None
    if isinstance(payload, dict):
        code = _optional_string(payload.get("code"))
        detail = _optional_string(payload.get("detail"))
        request_id = _optional_string(payload.get("request_id"))

    message = detail or f"The server rejected the request with HTTP {response.status_code}."
    hint = None

    if response.status_code == 401:
        exit_code = ExitCode.AUTHENTICATION_REJECTED
        hint = "Run 'translaguard login' again."
    elif response.status_code == 429:
        exit_code = ExitCode.REQUEST_REJECTED
        retry_after = response.headers.get("Retry-After")
        hint = (
            f"Retry after {retry_after} seconds."
            if retry_after
            else "Wait before retrying."
        )
    elif response.status_code >= 500:
        exit_code = ExitCode.SERVER
        hint = "The service or one of its dependencies is unavailable."
    else:
        exit_code = ExitCode.REQUEST_REJECTED

    return CliError(
        message,
        exit_code=exit_code,
        hint=hint,
        code=code,
        request_id=request_id,
    )


def _json_body(response: httpx.Response) -> dict[str, Any]:
    try:
        payload: Any = response.json()
    except ValueError:
        raise _unexpected_response("non-JSON body") from None
    if not isinstance(payload, dict):
        raise _unexpected_response("non-object body")
    return payload


def _session_from(payload: dict[str, Any], *, require_user: bool) -> Session:
    access_token = payload.get("access_token")
    refresh_token = payload.get("refresh_token")
    expires_in = payload.get("expires_in")
    if (
        not isinstance(access_token, str)
        or not access_token
        or not isinstance(refresh_token, str)
        or not refresh_token
        or not isinstance(expires_in, int)
    ):
        raise _unexpected_response("authentication")

    user = None
    raw_user = payload.get("user")
    if isinstance(raw_user, dict):
        user_id = raw_user.get("id")
        username = raw_user.get("username")
        if isinstance(user_id, str) and isinstance(username, str):
            user = User(id=user_id, username=username)
    if require_user and user is None:
        raise _unexpected_response("authentication")

    return Session(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
        user=user,
    )


def _translation_from(payload: dict[str, Any]) -> Translation:
    text = payload.get("translation")
    source_language = payload.get("source_language")
    target_language = payload.get("target_language")
    provider = payload.get("provider")
    model = payload.get("model")
    cached = payload.get("cached")
    latency_ms = payload.get("latency_ms")
    if (
        not isinstance(text, str)
        or not isinstance(source_language, str)
        or not isinstance(target_language, str)
        or not isinstance(provider, str)
        or not isinstance(model, str)
        or not isinstance(cached, bool)
        or not isinstance(latency_ms, int)
    ):
        raise _unexpected_response("translation")
    return Translation(
        text=text,
        source_language=source_language,
        target_language=target_language,
        provider=provider,
        model=model,
        cached=cached,
        latency_ms=latency_ms,
    )


def _language_from(item: Any) -> Language:
    if not isinstance(item, dict):
        raise _unexpected_response("language list")
    code = item.get("code")
    name = item.get("name")
    if not isinstance(code, str) or not isinstance(name, str):
        raise _unexpected_response("language list")
    return Language(code=code, name=name)


def _rate_limit_from(headers: httpx.Headers) -> RateLimit | None:
    try:
        return RateLimit(
            limit=int(headers["X-RateLimit-Limit"]),
            remaining=int(headers["X-RateLimit-Remaining"]),
            reset_after_seconds=int(headers["X-RateLimit-Reset"]),
        )
    except (KeyError, ValueError):
        return None


def _optional_string(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _string_field(payload: dict[str, Any], field: str, contract: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str):
        raise _unexpected_response(contract)
    return value


def _int_field(payload: dict[str, Any], field: str, contract: str) -> int:
    value = payload.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise _unexpected_response(contract)
    return value


def _unexpected_response(contract: str) -> CliError:
    return CliError(
        f"The server returned an unexpected {contract} response.",
        exit_code=ExitCode.SERVER,
        hint="The client and server versions may not match.",
    )
