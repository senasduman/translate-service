"""Access-token acquisition for commands that need authentication."""

from __future__ import annotations

from dataclasses import dataclass

from translaguard.cli.client import ApiClient
from translaguard.cli.credentials import CredentialStore, StoredCredential
from translaguard.cli.errors import CliError, ExitCode


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    access_token: str
    refresh_token: str
    username: str


def refresh_session(
    client: ApiClient,
    store: CredentialStore,
    account: str,
) -> AuthenticatedSession:
    """Rotate the stored refresh token and persist the replacement first.

    The server invalidates a refresh token as soon as it is rotated. Persisting
    the replacement before returning keeps the next invocation usable, and a
    failed write is reported instead of silently leaving a dead token.
    """

    credential = store.load(account)
    if credential is None:
        raise CliError(
            f"No stored session for {account}.",
            exit_code=ExitCode.NOT_AUTHENTICATED,
            hint=f"Run 'translaguard login --base-url {account}' first.",
        )

    try:
        session = client.refresh(credential.refresh_token)
    except CliError as error:
        if error.exit_code is ExitCode.AUTHENTICATION_REJECTED:
            store.delete(account)
            raise CliError(
                "The stored session is no longer valid.",
                exit_code=ExitCode.NOT_AUTHENTICATED,
                hint="Run 'translaguard login' again.",
                code=error.code,
                request_id=error.request_id,
            ) from None
        raise

    store.save(
        account,
        StoredCredential(
            refresh_token=session.refresh_token,
            username=credential.username,
        ),
    )
    return AuthenticatedSession(
        access_token=session.access_token,
        refresh_token=session.refresh_token,
        username=credential.username,
    )
