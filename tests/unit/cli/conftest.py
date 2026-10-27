"""Shared fakes for CLI tests: no live server and no operating-system keyring."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import httpx
import pytest

from translaguard.cli.client import ApiClient
from translaguard.cli.credentials import StoredCredential


class MemoryCredentialStore:
    """In-memory replacement for the OS keyring."""

    def __init__(self) -> None:
        self.saved: dict[str, StoredCredential] = {}

    def load(self, account: str) -> StoredCredential | None:
        return self.saved.get(account)

    def save(self, account: str, credential: StoredCredential) -> None:
        self.saved[account] = credential

    def delete(self, account: str) -> None:
        self.saved.pop(account, None)


@pytest.fixture
def store() -> MemoryCredentialStore:
    return MemoryCredentialStore()


@pytest.fixture
def api_factory() -> Iterator[
    Callable[[Callable[[httpx.Request], httpx.Response]], ApiClient]
]:
    clients: list[ApiClient] = []

    def build(handler: Callable[[httpx.Request], httpx.Response]) -> ApiClient:
        client = ApiClient("http://api.test", transport=httpx.MockTransport(handler))
        clients.append(client)
        return client

    yield build

    for client in clients:
        client.close()
