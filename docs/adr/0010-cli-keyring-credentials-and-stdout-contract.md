# ADR-0010: Store CLI refresh credentials in the OS keyring and keep stdout pipe-safe

- Status: Accepted
- Date: 2026-10-27

## Context

Milestone 5 adds a terminal client. The API already exposes a versioned REST
contract: `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`,
`GET /auth/me`, `POST /translations`, `GET /languages`, and `GET /usage`. The
browser client uses an `HttpOnly` refresh cookie because a browser cannot keep a
secret. A CLI can keep a secret, but a plaintext configuration file would leak it
to backups, shell history, and accidental commits.

The CLI must also be composable: `translaguard translate ... | other-tool` should
receive only the translation, while cache, latency, and rate-limit metadata must
not corrupt the pipe. Scripts need stable failure signals rather than parsing
English messages.

## Decision

### Credentials

- Only the rotating refresh token and the account name are persisted. The
  fifteen-minute access token lives in process memory and is never written to
  disk.
- Persistence uses the operating-system keyring through `keyring`, with the
  service name `translaguard-cli` and the normalized API origin as the account
  key. One credential is stored per server, so a user can switch between a local
  and a hosted deployment.
- A stored value is versioned JSON:
  `{"version":1,"refresh_token":"...","username":"..."}`. Unknown versions and
  malformed values are rejected instead of guessed at.
- Every authenticated command refreshes once. The replacement refresh token is
  written back before the command continues, because the server invalidates the
  old token during rotation.
- Passwords are read from a hidden prompt or from the first line of stdin
  (`--password-stdin`). There is no `--password` option, so the secret does not
  appear in shell history or the process list.
- The CLI never accepts refresh cookies and does not implement registration.
  Registration requires the Turnstile browser challenge; users create an account
  in the web client and then sign in from the terminal.

### HTTP boundary

- The CLI is an independent presentation client. It imports only
  `translaguard.cli.*` from the project and calls the public `/api/v1` contract
  over HTTP. It does not import application, domain, infrastructure, or HTTP
  presentation modules, and it does not touch PostgreSQL or Redis.
- The base URL comes from `--base-url` or `TRANSLAGUARD_BASE_URL`, defaulting to
  `http://127.0.0.1:8000`. A trailing `/api/v1` suffix is accepted and removed so
  both "origin" and "API root" inputs work.
- Local validation mirrors the public limits (5,000 characters and
  non-whitespace content) to fail fast, but the server remains authoritative.

### Output contract

- `translate` writes only the translated text plus a final newline to stdout.
  Source/target codes, provider, model, cache status, latency, and remaining rate
  limit go to stderr as one line. `--quiet` suppresses that line.
- `--json` writes the server response as JSON to stdout so scripts can read
  structured fields. Diagnostics still go to stderr.
- `languages` and `usage` write their data to stdout and a short summary to
  stderr. `login` and `logout` are human-oriented and write confirmations to
  stdout.
- Exit codes are stable: `0` success, `2` usage or local validation, `3` not
  authenticated or keyring unavailable/dead session, `4` the server rejected
  credentials, `5` network failure, `6` other client-side rejection including
  rate limits, `7` server or dependency failure, and `130` interrupt. RFC 9457
  `code` and `request_id` values are printed on stderr when present.

## Consequences

- Login state survives terminal restarts without a plaintext secret on disk. It
  depends on a working keyring backend; headless Linux hosts may need a Secret
  Service provider.
- Two CLI processes that refresh the same account concurrently can race. The
  server treats the second use of a rotated token as replay and revokes the token
  family. A future version could hold an OS file lock around refresh, but the
  current contract documents "one command at a time per account" and requires a
  new login after replay detection.
- If the keyring write fails after server-side rotation, the previous token is
  already dead. The CLI reports that state and asks the user to log in again
  rather than pretending the command succeeded.
- Any process that can read the user's keyring can act as that user until the
  refresh token expires. This is the same trust boundary as a saved SSH key.
- The stdout/stderr split makes the CLI safe in pipelines, but a translation that
  a user redirects into a file is unencrypted and may contain sensitive text.
  The help text warns against submitting secrets or personal data.

## Alternatives considered

- **Plaintext JSON or TOML configuration file:** rejected because it silently
  turns every backup, sync directory, and screen share into a credential leak.
- **Store both access and refresh tokens in the keyring:** rejected because the
  access token adds no resilience. It expires within fifteen minutes and would
  widen the set of reusable secrets on disk.
- **Reuse the refresh cookie with an HTTP cookie jar:** rejected because cookies
  add CSRF and path semantics that a single-user CLI does not need; the API
  already offers a body transport for non-browser clients.
- **Call application use cases in-process:** rejected because it would couple the
  CLI to server internals, bypass the public contract, and make deployment
  differences invisible.
- **Device-code or browser-based login:** a good future option, but it requires a
  new authorization-server surface; username and password over TLS is already
  implemented by the API.
- **Accept `--password`:** rejected because arguments are visible to other local
  users and are commonly recorded in shell history.
