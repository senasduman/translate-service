"""Base-URL, text-input, and password input rules for the CLI."""

from __future__ import annotations

from pathlib import Path
from typing import TextIO
from urllib.parse import urlsplit, urlunsplit

from translaguard.cli.errors import CliError, ExitCode

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
BASE_URL_ENV = "TRANSLAGUARD_BASE_URL"
MAX_TEXT_CHARACTERS = 5_000


def resolve_base_url(value: str | None) -> str:
    """Return a normalized HTTP origin without a trailing slash."""

    raw = (value or DEFAULT_BASE_URL).strip()
    parts = urlsplit(raw)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.netloc
        or parts.query
        or parts.fragment
    ):
        raise CliError(
            f"'{raw}' is not a valid API base URL.",
            exit_code=ExitCode.USAGE,
            hint="Use an origin such as https://example.onrender.com.",
        )

    path = parts.path.rstrip("/").removesuffix("/api/v1")
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def read_text_input(
    text: str | None,
    file_path: Path | None,
    stdin: TextIO,
) -> str:
    """Resolve exactly one text source and enforce the public API limit."""

    if file_path is not None:
        if text not in (None, "-"):
            raise CliError(
                "Provide either TEXT or --file, not both.",
                exit_code=ExitCode.USAGE,
            )
        try:
            text = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise CliError(
                f"Cannot read {file_path}: the file is not valid UTF-8.",
                exit_code=ExitCode.USAGE,
            ) from None
        except OSError as error:
            reason = error.strerror or error.__class__.__name__
            raise CliError(
                f"Cannot read {file_path}: {reason}.",
                exit_code=ExitCode.USAGE,
            ) from None
    elif text is None or text == "-":
        if stdin.isatty():
            raise CliError(
                "No input text was provided.",
                exit_code=ExitCode.USAGE,
                hint="Pass TEXT, use --file PATH, or pipe text on stdin.",
            )
        text = stdin.read()

    if not text.strip():
        raise CliError(
            "Input text must contain at least one non-whitespace character.",
            exit_code=ExitCode.USAGE,
        )
    if len(text) > MAX_TEXT_CHARACTERS:
        raise CliError(
            f"Input text is {len(text)} characters; the API limit is "
            f"{MAX_TEXT_CHARACTERS}.",
            exit_code=ExitCode.USAGE,
        )
    return text


def read_password(stdin: TextIO, *, from_stdin: bool) -> str:
    """Read a password without echoing it, or take one line from stdin."""

    if from_stdin:
        line = stdin.readline()
        if not line:
            raise CliError(
                "No password was provided on stdin.",
                exit_code=ExitCode.USAGE,
                hint="Pipe the password as the first line of stdin.",
            )
        password = line.rstrip("\r\n")
    else:
        import typer

        password = typer.prompt("Password", hide_input=True)

    if not password:
        raise CliError(
            "Password must not be empty.",
            exit_code=ExitCode.USAGE,
        )
    return password
