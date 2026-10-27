"""Credential storage tests without a real operating-system keyring."""

from __future__ import annotations

import sys
import types

import pytest

from translaguard.cli.credentials import (
    SERVICE_NAME,
    KeyringCredentialStore,
    StoredCredential,
)
from translaguard.cli.errors import CliError, ExitCode


class FakeKeyringError(Exception):
    pass


class FakePasswordDeleteError(FakeKeyringError):
    pass


class FakeKeyringModule(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("keyring")
        self.errors = types.SimpleNamespace(
            KeyringError=FakeKeyringError,
            PasswordDeleteError=FakePasswordDeleteError,
        )
        self.passwords: dict[tuple[str, str], str] = {}
        self.failure: Exception | None = None

    def get_password(self, service: str, account: str) -> str | None:
        if self.failure is not None:
            raise self.failure
        return self.passwords.get((service, account))

    def set_password(self, service: str, account: str, value: str) -> None:
        if self.failure is not None:
            raise self.failure
        self.passwords[(service, account)] = value

    def delete_password(self, service: str, account: str) -> None:
        if self.failure is not None:
            raise self.failure
        if (service, account) not in self.passwords:
            raise FakePasswordDeleteError
        del self.passwords[(service, account)]


@pytest.fixture
def fake_keyring(monkeypatch: pytest.MonkeyPatch) -> FakeKeyringModule:
    module = FakeKeyringModule()
    monkeypatch.setitem(sys.modules, "keyring", module)
    return module


def test_round_trip_stores_only_the_refresh_credential(
    fake_keyring: FakeKeyringModule,
) -> None:
    store = KeyringCredentialStore()
    credential = StoredCredential(refresh_token="refresh-1", username="ada")

    store.save("https://api.example.com", credential)
    loaded = store.load("https://api.example.com")

    assert loaded == credential
    raw = fake_keyring.passwords[(SERVICE_NAME, "https://api.example.com")]
    assert "refresh-1" in raw
    assert "access" not in raw
    assert "password" not in raw


def test_missing_entry_is_none(fake_keyring: FakeKeyringModule) -> None:
    assert KeyringCredentialStore().load("https://api.example.com") is None


def test_delete_is_idempotent(fake_keyring: FakeKeyringModule) -> None:
    store = KeyringCredentialStore()

    store.delete("https://api.example.com")

    assert fake_keyring.passwords == {}


def test_read_failure_is_reported_as_not_authenticated(
    fake_keyring: FakeKeyringModule,
) -> None:
    fake_keyring.failure = FakeKeyringError("locked")

    with pytest.raises(CliError) as captured:
        KeyringCredentialStore().load("https://api.example.com")

    assert captured.value.exit_code is ExitCode.NOT_AUTHENTICATED
    assert "keyring" in captured.value.message


def test_write_failure_is_reported_with_recovery_hint(
    fake_keyring: FakeKeyringModule,
) -> None:
    fake_keyring.failure = FakeKeyringError("locked")

    with pytest.raises(CliError) as captured:
        KeyringCredentialStore().save(
            "https://api.example.com",
            StoredCredential(refresh_token="refresh-1", username="ada"),
        )

    assert captured.value.exit_code is ExitCode.NOT_AUTHENTICATED
    assert "login" in (captured.value.hint or "")


def test_corrupt_value_is_rejected_without_echoing_it(
    fake_keyring: FakeKeyringModule,
) -> None:
    fake_keyring.passwords[(SERVICE_NAME, "https://api.example.com")] = "secret-garbage"

    with pytest.raises(CliError) as captured:
        KeyringCredentialStore().load("https://api.example.com")

    assert captured.value.exit_code is ExitCode.NOT_AUTHENTICATED
    assert "secret-garbage" not in captured.value.message
    assert "secret-garbage" not in (captured.value.hint or "")


def test_unknown_format_version_is_rejected() -> None:
    with pytest.raises(CliError):
        StoredCredential.from_json(
            '{"version":99,"refresh_token":"r","username":"ada"}',
            account="https://api.example.com",
        )


def test_serialized_payload_has_no_access_token() -> None:
    raw = StoredCredential(refresh_token="refresh-1", username="ada").to_json()

    assert "access_token" not in raw
    assert '"refresh_token":"refresh-1"' in raw
