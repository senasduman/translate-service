"""Cloudflare Turnstile server-side verification."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from translaguard.domain.authentication import (
    BotVerificationFailed,
    BotVerificationUnavailable,
    Clock,
)

_VERIFY_TIMEOUT_SECONDS = 5.0
_MAX_FUTURE_SKEW_SECONDS = 60.0


class TurnstileVerifier:
    """Verify one single-use registration challenge with Siteverify."""

    def __init__(
        self,
        *,
        secret_key: str,
        verify_url: str,
        expected_hostname: str | None,
        expected_action: str,
        max_age_seconds: int,
        clock: Clock,
        http_client: httpx.AsyncClient,
    ) -> None:
        self._secret_key = secret_key
        self._verify_url = verify_url
        self._expected_hostname = expected_hostname
        self._expected_action = expected_action
        self._max_age_seconds = max_age_seconds
        self._clock = clock
        self._http_client = http_client

    async def verify(self, *, token: str, remote_ip: str | None) -> None:
        if not token:
            raise BotVerificationFailed

        form: dict[str, str] = {
            "secret": self._secret_key,
            "response": token,
        }
        if remote_ip:
            form["remoteip"] = remote_ip

        try:
            response = await self._http_client.post(
                self._verify_url,
                data=form,
                timeout=_VERIFY_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError:
            raise BotVerificationUnavailable from None

        if response.status_code != 200:
            raise BotVerificationUnavailable

        try:
            payload: Any = response.json()
        except ValueError:
            raise BotVerificationUnavailable from None

        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise BotVerificationFailed

        if self._expected_hostname and payload.get("hostname") != (
            self._expected_hostname
        ):
            raise BotVerificationFailed

        if self._expected_action and payload.get("action") != self._expected_action:
            raise BotVerificationFailed

        challenge_ts = payload.get("challenge_ts")
        if not isinstance(challenge_ts, str):
            raise BotVerificationFailed

        try:
            issued_at = datetime.fromisoformat(challenge_ts)
        except ValueError:
            raise BotVerificationFailed from None
        if issued_at.tzinfo is None:
            issued_at = issued_at.replace(tzinfo=UTC)

        age_seconds = (self._clock.now() - issued_at).total_seconds()
        if (
            age_seconds < -_MAX_FUTURE_SKEW_SECONDS
            or age_seconds > self._max_age_seconds
        ):
            raise BotVerificationFailed


class DisabledBotVerifier:
    """Explicit development-only bypass; rejected in production settings."""

    async def verify(self, *, token: str, remote_ip: str | None) -> None:
        return None
