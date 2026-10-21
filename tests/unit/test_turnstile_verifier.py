from datetime import UTC, datetime, timedelta

import httpx
import pytest

from translaguard.domain.authentication import (
    BotVerificationFailed,
    BotVerificationUnavailable,
)
from translaguard.infrastructure.authentication.turnstile_verifier import (
    TurnstileVerifier,
)

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)


class FakeClock:
    def now(self) -> datetime:
        return NOW


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "success": True,
        "hostname": "translaguard.example",
        "action": "register",
        "challenge_ts": (NOW - timedelta(seconds=10)).isoformat(),
    }
    payload.update(overrides)
    return payload


def _verifier(
    handler: httpx.MockTransport,
    *,
    expected_hostname: str | None = "translaguard.example",
    expected_action: str = "register",
) -> tuple[TurnstileVerifier, httpx.AsyncClient]:
    client = httpx.AsyncClient(transport=handler)
    return (
        TurnstileVerifier(
            secret_key="turnstile-secret",
            verify_url="https://challenges.cloudflare.com/turnstile/v0/siteverify",
            expected_hostname=expected_hostname,
            expected_action=expected_action,
            max_age_seconds=300,
            clock=FakeClock(),
            http_client=client,
        ),
        client,
    )


async def test_accepts_valid_challenge() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        return httpx.Response(200, json=_payload())

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        await verifier.verify(token="valid-token", remote_ip="203.0.113.10")
    finally:
        await client.aclose()


async def test_rejects_unsuccessful_challenge() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_payload(success=False))

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        with pytest.raises(BotVerificationFailed):
            await verifier.verify(token="invalid-token", remote_ip=None)
    finally:
        await client.aclose()


async def test_rejects_wrong_hostname_and_action() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_payload(hostname="attacker.example", action="login"),
        )

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        with pytest.raises(BotVerificationFailed):
            await verifier.verify(token="valid-token", remote_ip=None)
    finally:
        await client.aclose()


async def test_rejects_stale_challenge() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_payload(
                challenge_ts=(NOW - timedelta(seconds=301)).isoformat()
            ),
        )

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        with pytest.raises(BotVerificationFailed):
            await verifier.verify(token="valid-token", remote_ip=None)
    finally:
        await client.aclose()


async def test_rejects_missing_timestamp() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        payload = _payload()
        del payload["challenge_ts"]
        return httpx.Response(200, json=payload)

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        with pytest.raises(BotVerificationFailed):
            await verifier.verify(token="valid-token", remote_ip=None)
    finally:
        await client.aclose()


async def test_fails_closed_on_transport_error() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("unavailable", request=request)

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        with pytest.raises(BotVerificationUnavailable):
            await verifier.verify(token="valid-token", remote_ip=None)
    finally:
        await client.aclose()


async def test_fails_closed_on_non_200_response() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        with pytest.raises(BotVerificationUnavailable):
            await verifier.verify(token="valid-token", remote_ip=None)
    finally:
        await client.aclose()


async def test_rejects_empty_token_without_network_call() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=_payload())

    verifier, client = _verifier(httpx.MockTransport(handler))
    try:
        with pytest.raises(BotVerificationFailed):
            await verifier.verify(token="", remote_ip=None)
    finally:
        await client.aclose()

    assert calls == 0
