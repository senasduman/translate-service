"""Typer entry point for the TranslaGuard command-line client."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

from translaguard.cli.auth import refresh_session
from translaguard.cli.client import ApiClient, TranslationOutcome
from translaguard.cli.credentials import (
    CredentialStore,
    KeyringCredentialStore,
    StoredCredential,
)
from translaguard.cli.errors import CliError, ExitCode
from translaguard.cli.inputs import (
    BASE_URL_ENV,
    read_password,
    read_text_input,
    resolve_base_url,
)

BaseUrlOption = Annotated[
    str | None,
    typer.Option(
        "--base-url",
        envvar=BASE_URL_ENV,
        help="API origin, for example https://translaguard.example.com.",
        show_default=False,
    ),
]
JsonOutputOption = Annotated[
    bool,
    typer.Option("--json", help="Print the full API response as JSON."),
]

app = typer.Typer(
    name="translaguard",
    help=(
        "Translate text through the TranslaGuard HTTP API. Do not submit "
        "secrets or personal data: translation text is sent to a third-party "
        "model provider."
    ),
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)

def _build_client(base_url: str) -> ApiClient:
    return ApiClient(base_url)


def _build_store() -> CredentialStore:
    return KeyringCredentialStore()


@contextmanager
def _error_boundary() -> Iterator[None]:
    try:
        yield
    except CliError as error:
        _report_error(error)
        raise typer.Exit(code=int(error.exit_code)) from None
    except KeyboardInterrupt:
        typer.echo("Interrupted.", err=True)
        raise typer.Exit(code=int(ExitCode.INTERRUPTED)) from None


def _report_error(error: CliError) -> None:
    typer.echo(f"error: {error.message}", err=True)
    if error.code:
        typer.echo(f"  code: {error.code}", err=True)
    if error.request_id:
        typer.echo(f"  request id: {error.request_id}", err=True)
    if error.hint:
        typer.echo(f"  hint: {error.hint}", err=True)


@app.command()
def login(
    username: Annotated[
        str | None,
        typer.Option("--username", "-u", help="Account name; prompted if omitted."),
    ] = None,
    password_stdin: Annotated[
        bool,
        typer.Option(
            "--password-stdin",
            help="Read the password from the first line of stdin.",
        ),
    ] = False,
    base_url: BaseUrlOption = None,
) -> None:
    """Sign in and store the refresh credential in the OS keyring."""

    with _error_boundary():
        origin = resolve_base_url(base_url)
        account_name = (username if username is not None else typer.prompt("Username"))
        account_name = account_name.strip()
        if not account_name:
            raise CliError(
                "Username must not be empty.",
                exit_code=ExitCode.USAGE,
            )

        password = read_password(sys.stdin, from_stdin=password_stdin)
        with _build_client(origin) as client:
            session = client.login(username=account_name, password=password)
        store = _build_store()
        store.save(
            origin,
            StoredCredential(
                refresh_token=session.refresh_token,
                username=session.user.username if session.user else account_name,
            ),
        )
        display_name = session.user.username if session.user else account_name
        typer.echo(f"Logged in as {display_name} at {origin}.")


@app.command()
def logout(base_url: BaseUrlOption = None) -> None:
    """Revoke the server session and remove the local credential."""

    with _error_boundary():
        origin = resolve_base_url(base_url)
        store = _build_store()
        if store.load(origin) is None:
            typer.echo(f"No stored session for {origin}; nothing to do.", err=True)
            return

        with _build_client(origin) as client:
            try:
                session = refresh_session(client, store, origin)
            except CliError as error:
                if error.exit_code is not ExitCode.NOT_AUTHENTICATED:
                    raise
                if store.load(origin) is not None:
                    raise
                typer.echo(
                    "Local credentials removed; the server session had "
                    "already expired.",
                    err=True,
                )
                return

            try:
                client.logout(
                    access_token=session.access_token,
                    refresh_token=session.refresh_token,
                )
            except CliError as error:
                if error.exit_code is not ExitCode.AUTHENTICATION_REJECTED:
                    raise CliError(
                        error.message,
                        exit_code=error.exit_code,
                        hint=(
                            "The server session may still be active. Local "
                            "credentials were kept so you can retry."
                        ),
                        code=error.code,
                        request_id=error.request_id,
                    ) from None

        store.delete(origin)
        typer.echo(f"Logged out from {origin}.")


@app.command()
def translate(
    to: Annotated[
        str,
        typer.Option("--to", "-t", help="Target language code, for example 'tr'."),
    ],
    text: Annotated[
        str | None,
        typer.Argument(help="Text to translate, or '-' to read stdin."),
    ] = None,
    source: Annotated[
        str,
        typer.Option("--from", "-f", help="Source language code or 'auto'."),
    ] = "auto",
    file_path: Annotated[
        Path | None,
        typer.Option("--file", help="Read UTF-8 text from a file."),
    ] = None,
    json_output: JsonOutputOption = False,
    quiet: Annotated[
        bool,
        typer.Option("--quiet", "-q", help="Suppress the metadata line on stderr."),
    ] = False,
    base_url: BaseUrlOption = None,
) -> None:
    """Translate one text; stdout contains only the translated text."""

    with _error_boundary():
        source_text = read_text_input(text, file_path, sys.stdin)
        origin = resolve_base_url(base_url)
        target_language = to.strip().lower()
        source_language = source.strip().lower() or "auto"
        if not target_language:
            raise CliError(
                "Target language must not be empty.",
                exit_code=ExitCode.USAGE,
            )

        with _build_client(origin) as client:
            store = _build_store()
            session = refresh_session(client, store, origin)
            outcome = client.translate(
                session.access_token,
                text=source_text,
                source_language=source_language,
                target_language=target_language,
            )

        if json_output:
            typer.echo(json.dumps(outcome.as_json(), ensure_ascii=False))
        else:
            typer.echo(outcome.translation.text)
        if not quiet and not json_output:
            typer.echo(_metadata_line(outcome), err=True)


@app.command()
def languages(
    json_output: JsonOutputOption = False,
    base_url: BaseUrlOption = None,
) -> None:
    """List the supported target languages."""

    with _error_boundary():
        origin = resolve_base_url(base_url)
        with _build_client(origin) as client:
            listing = client.languages()
        if json_output:
            typer.echo(json.dumps(listing.payload, ensure_ascii=False))
            return

        width = max((len(language.code) for language in listing.languages), default=2)
        for language in listing.languages:
            typer.echo(f"{language.code:<{width}}  {language.name}")
        auto_detect = "on" if listing.auto_detect else "off"
        typer.echo(
            f"{len(listing.languages)} languages ({listing.version}), "
            f"auto-detect {auto_detect}",
            err=True,
        )


@app.command()
def usage(
    json_output: JsonOutputOption = False,
    base_url: BaseUrlOption = None,
) -> None:
    """Show today's metadata-only translation usage."""

    with _error_boundary():
        origin = resolve_base_url(base_url)
        with _build_client(origin) as client:
            store = _build_store()
            session = refresh_session(client, store, origin)
            summary = client.usage(session.access_token)

        if json_output:
            typer.echo(json.dumps(summary.payload, ensure_ascii=False))
            return

        rows = (
            ("date", summary.date),
            ("requests", summary.requests),
            ("cache hits", summary.cache_hits),
            ("provider attempts", summary.provider_attempts),
            ("input characters", summary.input_characters),
            ("output characters", summary.output_characters),
            ("input tokens", summary.input_tokens),
            ("output tokens", summary.output_tokens),
        )
        width = max(len(label) for label, _ in rows)
        for label, value in rows:
            typer.echo(f"{label:<{width}}  {value}")


def _metadata_line(outcome: TranslationOutcome) -> str:
    translation = outcome.translation
    cached = "yes" if translation.cached else "no"
    parts = [
        f"{translation.source_language}->{translation.target_language}",
        f"{translation.provider}/{translation.model}",
        f"cached={cached}",
        f"latency={translation.latency_ms}ms",
    ]
    if outcome.rate_limit is not None:
        rate_limit = outcome.rate_limit
        parts.append(f"remaining={rate_limit.remaining}/{rate_limit.limit}")
    return " ".join(parts)


def main() -> None:
    """Console-script entry point with UTF-8 output on every platform."""

    _configure_standard_streams()
    app()


def _configure_standard_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            continue


__all__ = ["app", "main"]
