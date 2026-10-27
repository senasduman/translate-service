"""Stable CLI failures and documented process exit codes."""

from __future__ import annotations

from enum import IntEnum


class ExitCode(IntEnum):
    """Exit codes that scripts can branch on without parsing messages."""

    OK = 0
    USAGE = 2
    NOT_AUTHENTICATED = 3
    AUTHENTICATION_REJECTED = 4
    NETWORK = 5
    REQUEST_REJECTED = 6
    SERVER = 7
    INTERRUPTED = 130


class CliError(Exception):
    """A user-facing failure with a stable exit code and optional diagnostics."""

    def __init__(
        self,
        message: str,
        *,
        exit_code: ExitCode = ExitCode.REQUEST_REJECTED,
        hint: str | None = None,
        code: str | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code
        self.hint = hint
        self.code = code
        self.request_id = request_id
