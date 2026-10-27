# Learning and Implementation Roadmap

This roadmap is intentionally organized around learning outcomes. A milestone is
complete only when its concepts can be explained, its behavior is tested, and
its trade-offs are documented.

## Milestone 0 — Architecture and local tooling

### Learn

- Dependency inversion and clean-architecture boundaries.
- Python packaging with `uv` and reproducible lock files.
- Docker layers, multi-stage builds, and development containers.
- Twelve-factor configuration and secret separation.

### Build

- Python project skeleton and strict configuration model.
- Domain, application, infrastructure, and presentation packages.
- Local PostgreSQL and Redis through Docker Compose.
- `/health/live`, `/health/ready`, request IDs, and structured logs.
- Initial migration and CI skeleton.

### Exit criteria

- Domain and application packages import no framework or vendor module.
- The API starts locally from a documented command.
- Missing required configuration fails at startup with a safe message.
- Unit, type, and lint checks run locally and in CI.

## Milestone 1 — Authentication fundamentals

### Learn

- Password hashing versus encryption.
- Argon2id cost parameters and memory-constrained deployments.
- JWT signatures, claims, expiry, and algorithm-confusion risks.
- Refresh-token rotation, token families, replay detection, and transactions.
- Browser cookie properties and CLI credential storage.

### Build

- User and refresh-session migrations and repositories.
- Username/password registration protected by Turnstile.
- Login with enumeration-resistant behavior.
- Ed25519 access tokens and opaque refresh tokens.
- Refresh rotation, reuse detection, logout, and Redis JTI denylist.
- API authentication contract tests for cookie and body refresh flows. Browser
  and CLI-specific client tests land with their own milestones.

### Exit criteria

- No raw password or refresh token is stored.
- Concurrent refresh requests cannot both succeed.
- Reusing a rotated token revokes its complete family.
- Wrong JWT algorithm, issuer, audience, or time claims are rejected.

Implementation status: the API slice and its unit, HTTP contract, and PostgreSQL
concurrency tests are complete. The browser client and its Playwright coverage
were delivered in Milestone 4; the CLI remains Milestone 5.

## Milestone 2 — Gemini translation boundary

### Learn

- Gemini Developer API quotas and async SDK lifecycle.
- System instructions versus user content.
- JSON Schema structured output and its security limitations.
- Provider adapters, timeouts, retries, and stable application errors.
- Automatic language detection and BCP-47/ISO language-code trade-offs.

### Build

- `TranslationProvider` port and Gemini adapter.
- Versioned request/response transport contracts.
- Fixed server-created JSON envelope and immutable instruction.
- Pydantic response schema with no additional properties.
- Language allowlist, input size limits, output validation, and metadata events.
- Mocked provider tests and opt-in live contract tests.

### Exit criteria

- Application tests run without a Gemini key.
- Provider-specific exceptions never escape through the public API.
- A malformed or extra-key model response is rejected.
- No translation body reaches PostgreSQL or logs.

Implementation status: complete. The domain port, Gemini adapter, fixed JSON
envelope, strict Pydantic schema with `additionalProperties: false`, language
allowlist, input/output bounds, authenticated `/api/v1/translations` endpoint,
versioned `/api/v1/languages` endpoint, metadata-only structured events, mocked
provider tests, HTTP contract tests, and an opt-in live Gemini test are in place.
M2 wrote no translation rows to PostgreSQL. Cache, rate limits, retries,
metadata persistence, and the usage endpoint were deferred to Milestone 3.

The default model is `gemini-3.8-flash`. The original design targeted
`gemini-2.5-flash`, but the provider now rejects that model for new API users.
The model name remains configuration so an operator can move to another
supported Flash model without changing the port. A live test on 2026-10-22
confirmed the structured response contract with the current model; cold-start
latency required a 60-second timeout.

## Milestone 3 — Cache, limits, and resilience

### Learn

- Cache keys, canonicalization, TTLs, and invalidation by version.
- HMAC versus ordinary hashing and authenticated encryption with AES-GCM.
- Token-bucket/sliding-window rate limits and distributed locks.
- Cache stampedes, idempotent work, and fail-open versus fail-closed behavior.
- Warm latency, provider latency, and cold-start measurement.

### Build

- HMAC cache keys and encrypted cache values.
- Per-user and global provider budgets.
- Rate-limit response headers and `Retry-After`.
- Distributed request lock with cache recheck.
- Jittered retries on top of the M2 bounded Gemini timeout.
- Metadata-only usage endpoint and benchmark harness.

### Exit criteria

- An identical warm request does not call Gemini.
- Concurrent identical misses cause only one provider call.
- Redis contains no plaintext source or translation.
- Cache hits and provider attempts consume the intended separate limits.
- Warm performance is reported by a repeatable command, not an anecdote.

Implementation status: complete for the translation slice. The repository now
contains HMAC-SHA256 cache keys, AES-GCM cache values with the cache key as
authenticated data, a 24-hour default TTL, a Redis owner-token lock with cache
recheck, user request and provider-attempt token buckets, rate-limit headers,
`Retry-After` error responses, jittered retries, provider quota-error mapping,
metadata persistence to `translation_usage`, and the authenticated
`GET /api/v1/usage` endpoint.

Verification includes fake-provider tests for warm hits, separate request and
provider budgets, retry attempts, quota errors, and concurrent miss coalescing.
Cache tests inspect raw Redis values and prove plaintext is absent; tampered
values are rejected as misses. The repeatable warm-cache command is:

```powershell
uv run python scripts/benchmark_warm_cache.py --iterations 200
```

It uses `fakeredis` and a fake provider, reports p50/p95/p99 warm-cache latency,
and verifies one provider call. It does not measure Upstash network latency or
cold start. Registration and login rate limits remain future authentication
hardening rather than part of this translation-resilience status.

## Milestone 4 — React demo

Implementation status: complete. The React 19 and TypeScript client in
`clients/web` provides registration, login, logout, scheduled and on-demand
access-token refresh, translation with automatic source display and target
selection, cache/latency/rate-limit/daily-usage indicators, an Injection Lab,
cold-start and Gemini Free Tier notices, and responsive keyboard-accessible
layouts.

The access token is held only in memory. The refresh token is accepted only
through its scoped `HttpOnly` cookie. A shared refresh promise prevents
concurrent requests from starting parallel token rotations.

FastAPI serves the compiled client from `WEB_DIST_PATH`, with a guarded SPA
history fallback, immutable caching for hashed assets, and `no-cache` for
`index.html`. The root Dockerfile builds the client in a Node stage and copies
the assets into the non-root Python runtime image. A security-header middleware
adds CSP, framing, referrer, permissions, MIME-sniffing, and HTTPS HSTS headers.

Playwright builds with the mock Turnstile challenge, starts Vite preview, and
route-mocks `/api/v1`. The five browser flows cover registration, login,
translation signals, transparent refresh, logout, storage hygiene, the Injection
Lab, and mobile overflow. CI also builds the production image with the mock
challenge. Live Turnstile and live API calls remain outside the default browser
suite. Registration and login rate limits remain future authentication
hardening.

### Learn

- Same-origin deployment and browser authentication flows.
- Keeping access tokens out of local storage.
- API error modelling, loading states, and accessibility.
- Content Security Policy requirements for a SPA and Turnstile.

### Build

- Registration, login, logout, and transparent refresh behavior.
- Translation form with automatic language display and target selection.
- Cache, latency, and daily-usage indicators.
- Injection Lab with safe example payloads.
- Cold-start and Gemini Free Tier privacy notices.
- Responsive and keyboard-accessible UI.

### Exit criteria

- The browser stores no access token in persistent JavaScript storage.
- Auth and translation flows pass Playwright tests.
- Turnstile production and test keys are separated.
- Web assets are built into and served from the API container.

## Milestone 5 — CLI client

### Learn

- Designing a stable CLI contract over HTTP.
- Standard input/output conventions and exit codes.
- Secure local credential storage and non-interactive use.

### Build

- `login`, `logout`, `translate`, `languages`, and `usage` commands.
- Direct text, stdin, and file input up to the API limit.
- Refresh credential storage through OS keyring.
- Translation-only stdout so the CLI can be composed with other tools;
  diagnostics and metadata go to stderr.

### Exit criteria

- CLI does not import server application or infrastructure code.
- Credentials are not written to plaintext configuration files.
- Network and API failures have stable non-zero exit codes.
- CLI tests require neither a live server nor OS keyring access.

Implementation status: complete. The `translaguard` console script in
`src/translaguard/cli` implements `login`, `logout`, `translate`, `languages`,
and `usage` against the public `/api/v1` contract. Translation text can come from
an argument, stdin, or a UTF-8 file up to the 5,000-character API limit.

Only the rotating refresh token and account name are persisted, in the
operating-system keyring under the `translaguard-cli` service and a normalized
per-origin account. The access token stays in process memory. Each authenticated
command rotates the refresh token once and writes the replacement before
continuing.

`translate` writes only the translated text to stdout and metadata to stderr,
with `--quiet` and `--json` modes. Exit codes are stable: `0` success, `2` usage,
`3` not authenticated or keyring failure, `4` rejected credentials, `5` network,
`6` request rejection, `7` server failure, and `130` interrupt. Tests use a mocked
HTTP transport and an in-memory credential store, and an AST test enforces that
the CLI imports no server application, domain, infrastructure, or presentation
module.

Registration remains a web-only flow because it requires the Turnstile browser
challenge. Two concurrent CLI refreshes for one account can trigger reuse
detection and require a new login; this is documented as a known limitation in
`docs/cli.md` and ADR-0010.

## Milestone 6 — Hardening and publication

### Learn

- CI security gates, dependency scanning, and container scanning.
- Database migration behavior during deployment.
- Free-tier cold starts, memory limits, quotas, and operational trade-offs.
- Writing honest CV impact statements from measurements.

### Build

- Full unit, integration, API, web, CLI, and adversarial test suites.
- Ruff, mypy, pytest coverage, Bandit, pip-audit, Gitleaks, and Trivy jobs.
- Multi-stage production Dockerfile and `render.yaml`.
- Neon, Upstash, Turnstile, Gemini, and Render environment setup guide.
- Architecture diagrams, threat model, runbook, and measured benchmark report.
- Live smoke test after a successful main-branch deployment.

### Exit criteria

- Core application branch coverage is at least 85%.
- The live application recovers correctly from a documented cold start.
- No payment method is attached to the free deployment path.
- README links to the live demo, OpenAPI specification, security document, and
  reproducible performance report.
- CV bullets contain only observed features and measured results.

Implementation status: hardening and deployment artifacts are complete; live
deployment verification is pending.

Completed:

- branch-coverage enforcement at 85% (measured 88.34% for
  `translaguard.application` and `translaguard.domain`);
- Bandit, pip-audit, Gitleaks, and Trivy filesystem and image gates in CI, with
  no findings at scan time;
- a production container image built locally, scanned clean after Debian
  security updates, and smoke-tested with migrations and the full authentication
  flow;
- a checks-gated Render Blueprint with a free Docker web service, `/health/live`
  health check, production Turnstile and HTTPS cookie settings, and secrets kept
  out of Git;
- a serialized, manual GitHub Actions migration workflow because Render's free
  plan does not support pre-deploy commands (ADR-0011);
- deployment, runbook, benchmark, and measured-impact documentation;
- an MIT license, contribution guide, code of conduct, security policy,
  issue/PR templates, changelog, and release process;
- a repeatable 200-iteration warm-cache report (p50 0.772 ms, p95 0.878 ms,
  p99 1.066 ms, one provider call).

Pending:

- applying the Blueprint to a live Render workspace and creating the Neon,
  Upstash, Turnstile, and Gemini resources;
- running the live smoke test and recording cold-start and live latency;
- linking a live demo URL and OpenAPI URL;
- tagging and publishing the first release after live verification.

The pending items require provider accounts, credentials, and a running Docker
daemon. They are not claimed as complete.

## Suggested learning rhythm

For each milestone:

1. Read the linked primary documentation.
2. Write down questions and expected behavior before implementation.
3. Implement one vertical slice at a time.
4. Add a unit or integration test with each behavior.
5. Inspect the resulting database, Redis state, network request, or token rather
   than treating the library as a black box.
6. Record an ADR when a meaningful alternative is rejected.
7. Refactor only after the behavior is protected by tests.
8. Finish with a short note explaining what was learned and what remains risky.

