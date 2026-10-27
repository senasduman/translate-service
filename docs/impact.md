# Measured Impact and CV Notes

This document separates claims that are supported by repository evidence from
claims that are not yet measured. Use only the verified section in a CV,
portfolio, or interview answer.

## 1. Verified claims

Each claim has a reproducible source.

| Claim | Evidence |
| --- | --- |
| Built a FastAPI translation service with clean-architecture boundaries across domain, application, infrastructure, and presentation layers | `src/translaguard/`, [architecture](architecture.md), AST boundary tests |
| Implemented first-party authentication with Argon2id hashing, 15-minute Ed25519 access tokens, opaque rotating refresh tokens, replay detection, session-family revocation, and logout denylisting | [authentication design](security.md), [ADR-0004](adr/0004-first-party-authentication.md), unit/HTTP/PostgreSQL tests |
| Protected registration with Cloudflare Turnstile and kept registration web-only because it requires the browser challenge | `src/translaguard/infrastructure/`, [deployment guide](deployment.md) |
| Implemented an authenticated Gemini translation boundary with a fixed server-owned JSON envelope, strict output schema, language allowlist, and output-size validation | [ADR-0007](adr/0007-fixed-json-envelope-and-strict-gemini-schema.md), `tests/unit/` |
| Added an AES-GCM encrypted Redis cache with HMAC-SHA256 keys, a 24-hour TTL, stampede protection, token-bucket request/provider budgets, bounded retries, and `429`/`503` failure contracts | [ADR-0008](adr/0008-encrypted-cache-budgets-and-coalesced-retries.md), cache/limiter tests |
| Persisted metadata only: language codes, character counts, cache status, duration, provider, outcome, and token counts, with no source or translated text | [ADR-0003](adr/0003-metadata-only-persistence.md), privacy tests |
| Built a React and TypeScript client with in-memory access tokens, an `HttpOnly` refresh cookie, transparent refresh, cache/usage indicators, an Injection Lab, and Playwright flows | [ADR-0009](adr/0009-browser-credentials-and-same-origin-spa.md), `clients/web/` |
| Built a Typer CLI with login/logout, translation from arguments, stdin or files, languages, usage, OS-keyring credentials, pipe-safe stdout, JSON output, and stable exit codes | [ADR-0010](adr/0010-cli-keyring-credentials-and-stdout-contract.md), [CLI guide](cli.md), 51 CLI tests |
| Reached 235 passing tests with 12 deselected integration/live tests | `uv run pytest -q` on 2026-10-27 |
| Reached 88.34% branch coverage for `translaguard.application` and `translaguard.domain` against an 85% gate | `uv run pytest --cov --cov-branch`, [pyproject.toml](../pyproject.toml) |
| Removed Bandit findings and configured the scan to fail CI | `uv run bandit -c pyproject.toml -r src` exits 0 |
| Resolved all known Python dependency vulnerabilities at scan time | `uv run pip-audit --progress-spinner off` reports no known vulnerabilities |
| Scanned full Git history for secrets with no leaks | Gitleaks 8.30.1 full-history scan, `no leaks found` |
| Scanned the repository for HIGH/CRITICAL vulnerabilities, secrets, and misconfigurations with no findings | Trivy 0.76.1 filesystem scan, 0 findings |
| Built the production Docker image locally and scanned it with no HIGH/CRITICAL findings | image `sha256:e351f458…`, Trivy 0.76.1 image scan exit 0 after Debian security updates |
| Ran Alembic migrations inside the built image and smoke-tested the full authentication flow against the running container | `alembic upgrade head` (0001–0003), register/me/usage/login/refresh/logout over HTTP; post-logout refresh and access token returned `401` |
| Verified the CLI against the running container, not only mocked transports | keyring login, JSON usage, and languages succeeded; disabled provider returned exit 7; after logout usage returned exit 3; the keyring held only `version`, `username`, and `refresh_token` |
| Measured in-process warm-cache latency with a repeatable harness | p50 0.772 ms, p95 0.878 ms, p99 1.066 ms over 200 hits, one provider call, [report](benchmark-report.md) |
| Defined and tested stable failure contracts for auth, rate limits, provider quota, provider timeout, malformed output, and dependency outages | [failure policy](security.md), `tests/unit/` |
| Added CI gates for linting, typing, coverage, tests, migrations, Compose, Docker build, web build/Playwright, Bandit, pip-audit, Gitleaks, and Trivy | `.github/workflows/ci.yml` |
| Added Infrastructure-as-code deployment artifacts: a Render Blueprint, a Docker image, and a manual migration workflow | `render.yaml`, `Dockerfile`, `.github/workflows/migrate.yml`, [deployment guide](deployment.md) |
| Released the project under the MIT License with contribution, security, and release documentation | `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, [release process](release.md) |

## 2. Safe CV bullets

These bullets use only the verified claims above:

- Designed and built a secure AI translation service with FastAPI, PostgreSQL,
  Redis, React, and a Typer CLI, using clean-architecture boundaries and
  dependency inversion.
- Implemented first-party authentication with Argon2id, short-lived Ed25519 JWTs,
  rotating refresh tokens, replay detection, and session-family revocation.
- Built a translation boundary with a fixed prompt envelope, strict structured
  output validation, an encrypted cache, distributed locking, token-bucket
  budgets, bounded retries, and stable RFC 9457 error contracts.
- Reached 235 passing tests and 88.34% branch coverage for the core application
  and domain layers, with PostgreSQL integration, HTTP contract, CLI, and
  Playwright coverage.
- Added CI security gates with Bandit, pip-audit, Gitleaks, and Trivy; removed all
  known dependency vulnerabilities and secret-scanning findings at scan time.
- Built and scanned a production container image, applied Debian security updates
  at build time, and smoke-tested migrations plus the authentication flow against
  the running image.
- Measured a 0.772 ms p50 warm-cache path with a repeatable benchmark that
  verifies one provider call across 200 cache hits.
- Delivered browser, CLI, and REST clients over one versioned API, including
  in-memory browser tokens, OS-keyring CLI credentials, and pipe-safe CLI output.
- Documented architecture, threat model, ADRs, deployment, migration, incident
  response, and benchmark methodology as part of the deliverable.

## 3. Claims that are not yet supported

Do **not** claim any of the following until the corresponding evidence exists:

- a live public deployment, uptime, availability, or user count;
- hosted latency, throughput, or cold-start time;
- production readiness or a production SLA;
- that prompt injection is prevented or eliminated;
- that the service is free of all vulnerabilities;
- that 88.34% is overall project coverage (it covers two packages, not the web
  client or infrastructure);
- that the benchmark reflects Upstash, Neon, Gemini, or Render performance;
- that migrations run automatically during deploys (they do not on the free
  plan).

## 4. Interview framing

**Problem:** most AI demos stop at a prompt call. The hard part is the service
around it: identity, abuse control, privacy, failure behavior, and reproducible
evidence.

**What was built:** one deployable service with three clients, a provider port, a
strict translation boundary, encrypted caching, distributed limits, metadata-only
persistence, and operational documentation.

**What was measured:** 235 tests, 88.34% branch coverage for the core packages, a
sub-millisecond in-process warm-cache path, and clean Bandit, pip-audit, Gitleaks,
and Trivy runs.

**What remains honest:** the live free-tier deployment and its cold start are not
yet measured. The decision lab is experimental and disabled in production. LLM
prompt injection is mitigated with layered controls, not solved.

**Trade-off worth discussing:** the free deployment cannot run a pre-deploy
migration command. The project uses an explicit, serialized GitHub Actions
migration workflow instead, which makes the schema step visible and reversible
only through forward migrations.
