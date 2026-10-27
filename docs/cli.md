# TranslaGuard CLI

The CLI is an independent HTTP client for the public `/api/v1` contract. It never
imports server code and never connects directly to PostgreSQL or Redis.

## Install

From the repository root:

```powershell
uv sync --extra cli
uv run translaguard --help
```

This installs the `translaguard` console script into the project virtual
environment. Activate `.venv` to call it directly, or keep using `uv run`. The
same code runs with `python -m translaguard.cli` without the entry point.

The examples below assume the virtual environment is active so `translaguard`
resolves to that script. Prefix each command with `uv run` otherwise.

## Sign in

Create an account in the web client first. Registration requires the Cloudflare
Turnstile challenge, which the CLI intentionally does not automate.

```powershell
translaguard login --username ada
```

The password is read from a hidden prompt. For scripts, pipe one line instead:

```powershell
Get-Content .\password.txt | translaguard login --username ada --password-stdin
```

The refresh credential is stored in the operating-system keyring under the
service name `translaguard-cli`, keyed by the normalized API origin. The
fifteen-minute access token is kept only in process memory.

## Point at a server

The default API origin is `http://127.0.0.1:8000`. Use `--base-url` or the
`TRANSLAGUARD_BASE_URL` environment variable for another deployment:

```powershell
$env:TRANSLAGUARD_BASE_URL = "https://translaguard.example.com"
translaguard translate "Hello, world." --to tr
```

A trailing `/api/v1` is accepted. Credentials are stored per origin, so local and
hosted sessions do not overwrite each other.

## Translate

```powershell
translaguard translate "Hello, world." --to tr
translaguard translate "Hello, world." --to tr --from en
Get-Content .\article.txt | translaguard translate --to de
translaguard translate --file .\article.txt --to de
```

- stdout contains only the translated text, so the command can be piped.
- stdout and stderr are UTF-8, including on Windows consoles that default to a
  legacy code page.
- stderr contains one metadata line: source and target codes, provider, model,
  cache status, latency, and remaining rate limit.
- `--quiet` suppresses the metadata line.
- `--json` prints the API response as JSON on stdout instead.
- Text is limited to 5,000 characters. The CLI rejects blank input, conflicting
  sources, and invalid UTF-8 files before it calls the API.
- Translation text is sent to the configured model provider. Do not submit
  secrets or personal data.

```powershell
translaguard translate "Hello, world." --to tr --quiet > translation.txt
```

## Languages and usage

```powershell
translaguard languages
translaguard languages --json
translaguard usage
translaguard usage --json
```

`languages` is public. `usage` refreshes the session and shows today's
metadata-only counters.

## Log out

```powershell
translaguard logout
```

Logout revokes the server-side session, denylists the access-token JTI, and
deletes the keyring entry. If the network is unavailable, local credentials are
kept so the command can be retried. If the server already considers the session
invalid, local credentials are still removed.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 2 | Invalid usage or local input validation |
| 3 | Not signed in, dead session, or keyring unavailable |
| 4 | The server rejected the access or refresh credential |
| 5 | Network failure or timeout |
| 6 | Other request rejection, including rate limits |
| 7 | Server or dependency failure |
| 130 | Interrupted with Ctrl+C |

Errors are written to stderr. When the API returns an RFC 9457 problem body, the
CLI prints its stable `code` and `request_id` so a failure can be correlated with
server logs.

## Known limitations

- One command per account at a time. Two simultaneous refreshes can rotate the
  same token; the server then treats the second use as replay and revokes the
  token family, requiring a new login.
- A headless Linux session needs a working Secret Service (or another supported
  keyring backend).
- There is no offline mode, batch mode, or registration command yet.
