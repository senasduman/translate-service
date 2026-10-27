"""Refresh-credential storage backed by the operating-system keyring."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

from translaguard.cli.errors import CliError, ExitCode

SERVICE_NAME = "translaguard-cli"
_FORMAT_VERSION = 1


@dataclass(frozen=True, slots=True)
class StoredCredential:
    """The single long-lived secret kept between CLI invocations."""

    refresh_token: str
    username: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "version": _FORMAT_VERSION,
                "refresh_token": self.refresh_token,
                "username": self.username,
            },
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, raw: str, *, account: str) -> StoredCredential:
        try:
            payload: Any = json.loads(raw)
        except ValueError:
            raise _corrupt_credential(account) from None

        if (
            not isinstance(payload, dict)
            or payload.get("version") != _FORMAT_VERSION
        ):
            raise _corrupt_credential(account)

        refresh_token = payload.get("refresh_token")
        username = payload.get("username")
        if (
            not isinstance(refresh_token, str)
            or not refresh_token
            or not isinstance(username, str)
        ):
            raise _corrupt_credential(account)

        return cls(refresh_token=refresh_token, username=username)


class CredentialStore(Protocol):
    """Storage boundary so tests never need an operating-system keyring."""

    def load(self, account: str) -> StoredCredential | None: ...

    def save(self, account: str, credential: StoredCredential) -> None: ...

    def delete(self, account: str) -> None: ...


class KeyringCredentialStore:
    """Store one refresh credential per API origin in the OS keyring."""

    def __init__(self, service: str = SERVICE_NAME) -> None:
        self._service = service
        self._keyring: Any | None = None
        self._errors: Any | None = None

    def load(self, account: str) -> StoredCredential | None:
        keyring, errors = self._backend()
        try:
            raw = keyring.get_password(self._service, account)
        except errors.KeyringError:
            raise _keyring_unavailable() from None
        if raw is None:
            return None
        return StoredCredential.from_json(raw, account=account)

    def save(self, account: str, credential: StoredCredential) -> None:
        keyring, errors = self._backend()
        try:
            keyring.set_password(self._service, account, credential.to_json())
        except errors.KeyringError:
            raise CliError(
                "Could not save the session to the operating-system keyring.",
                exit_code=ExitCode.NOT_AUTHENTICATED,
                hint=(
                    "Unlock the keyring and retry. If the server already rotated "
                    "the token, run 'translaguard login' again."
                ),
            ) from None

    def delete(self, account: str) -> None:
        keyring, errors = self._backend()
        try:
            keyring.delete_password(self._service, account)
        except errors.PasswordDeleteError:
            return
        except errors.KeyringError:
            raise _keyring_unavailable() from None

    def _backend(self) -> tuple[Any, Any]:
        if self._keyring is None:
            try:
                import keyring
                from keyring import errors
            except ImportError:
                raise CliError(
                    "The CLI dependencies are not installed.",
                    exit_code=ExitCode.NOT_AUTHENTICATED,
                    hint="Install them with 'pip install translaguard[cli]'.",
                ) from None
            self._keyring = keyring
            self._errors = errors
        assert self._errors is not None
        return self._keyring, self._errors


def _keyring_unavailable() -> CliError:
    return CliError(
        "The operating-system keyring is unavailable.",
        exit_code=ExitCode.NOT_AUTHENTICATED,
        hint=(
            "Unlock the keyring or configure a supported secret service, "
            "then retry."
        ),
    )


def _corrupt_credential(account: str) -> CliError:
    return CliError(
        "The stored CLI credential cannot be read.",
        exit_code=ExitCode.NOT_AUTHENTICATED,
        hint=(
            f"Run 'translaguard logout --base-url {account}' and sign in "
            "again."
        ),
    )
