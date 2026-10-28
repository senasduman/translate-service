# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project intends
to follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

No version has been tagged or published yet. The first planned release is
`0.1.0`, pending live deployment verification.

## [Unreleased]

### Added

- MIT license, contribution guide, code of conduct, security policy, issue forms,
  pull-request template, changelog, and release process.
- Coverage enforcement at 85% branch coverage for the application and domain
  packages (measured 88.34%).
- CI security job for Bandit, pip-audit, Gitleaks over full history, and a Trivy
  filesystem scan.
- CI builds the production image and scans it with Trivy for HIGH/CRITICAL
  vulnerabilities and secrets.
- Render Blueprint with a free Docker web service and a `/health/live` check.
- Manual, serialized GitHub Actions migration workflow and ADR-0011.
- Deployment guide, operations runbook, benchmark report, and measured-impact
  notes.
- Designed API reference at `/docs` with numbered schemas, local fonts, a search
  field, and a responsive dark theme.
- Step-by-step CLI guide at `/cli` with a command map, seven walkthrough steps,
  an exit-code table, limits, and copy buttons.
- A CLI guide shortcut on the workspace masthead, plus links from the API
  reference and the site footer.

### Changed

- Upgraded vulnerable dependencies, including aiohttp, certifi, filelock,
  multidict, PyJWT, urllib3, virtualenv, and yarl.
- Replaced invariant assertions in production code with explicit errors so
  optimized Python runs cannot skip them.
- The container now honors Render's `PORT` variable and falls back to 8000.
- The Docker build copies the license file and applies available Debian security
  updates before the image scan, removing fixed HIGH/CRITICAL base-image findings.

## [0.1.0] - Unreleased

### Added

- FastAPI service with validated settings, liveness/readiness checks, request IDs,
  structured logs, and PostgreSQL/Redis Compose services.
- Argon2id registration and login, Ed25519 access tokens, rotating opaque refresh
  tokens, replay detection, session-family revocation, logout denylisting, and
  Turnstile-protected registration.
- Authenticated single-text translation through Gemini with a fixed JSON
  envelope, strict output schema, language allowlist, and size limits.
- HMAC-SHA256 cache keys, AES-GCM encrypted cache values, a 24-hour TTL,
  cache-miss locking, token-bucket request/provider budgets, jittered retries, and
  stable rate-limit headers.
- Metadata-only usage persistence and a daily usage endpoint.
- React and TypeScript web client with in-memory access tokens, transparent
  refresh, cache/latency/usage indicators, Injection Lab, and CSP.
- Typer CLI with login/logout, translation from arguments, stdin, or files,
  languages, usage, OS-keyring credentials, pipe-safe stdout, and stable exit
  codes.
- Experimental, disabled-by-default Ollaya decision lab with shadow/enforce
  configuration.
- Unit, HTTP contract, PostgreSQL integration, fake-provider, cache, limiter,
  CLI, and Playwright test suites.
- GitHub Actions CI for linting, typing, tests, migrations, Compose, Docker build,
  web build, and browser flows.
