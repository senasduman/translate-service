# Contributing to TranslaGuard

Thank you for considering a contribution. TranslaGuard is an educational
reference project, so changes should preserve its architecture, privacy
guarantees, and evidence-based documentation.

By participating, you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- Report a reproducible bug with sanitized logs and a request ID.
- Improve documentation, diagrams, or the learning roadmap.
- Add tests for uncovered failure behavior.
- Propose a focused feature that fits the project scope.
- Improve accessibility, performance measurement, or deployment reliability.

Do not open a public issue for a security vulnerability. Follow
[SECURITY.md](SECURITY.md).

## Development setup

Requirements: Python 3.12+, `uv`, Docker, and (for the web client) Node 24 with
pnpm 10.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
uv sync --all-extras
uv run python scripts/generate_dev_keys.py --write .env
docker compose up -d postgres redis
uv run alembic upgrade head
uv run uvicorn translaguard.bootstrap:create_app --factory --reload
```

Run the web client from `clients/web` with `pnpm install` and `pnpm dev`. The Vite
server proxies `/api`, `/health`, `/docs`, and `/openapi.json` to the API.

Never commit `.env`, real API keys, JWTs, refresh tokens, or translation text.
Use the placeholder values in `.env.example`.

## Quality gates

Run these before opening a pull request:

```powershell
uv run ruff check src tests migrations scripts
uv run mypy src tests
uv run pytest --cov --cov-branch --cov-report=term-missing
uv run bandit -c pyproject.toml -r src
uv run pip-audit --progress-spinner off
uv run python scripts/benchmark_warm_cache.py --iterations 200
```

For web changes:

```powershell
cd clients/web
pnpm lint
pnpm build
pnpm test:e2e
```

Integration tests need PostgreSQL and Redis:

```powershell
$env:TEST_DATABASE_URL = "postgresql+asyncpg://user:password@localhost:5432/translaguard_test"
uv run pytest -m "integration and not ollaya and not gemini"
```

Live Ollaya and Gemini tests are opt-in and must not run in the default suite.

## Architecture rules

- Domain and application code must not import FastAPI, SQLAlchemy, Redis,
  Gemini, or other vendor modules.
- External systems enter through ports implemented in `infrastructure`.
- The CLI is an independent HTTP client. It must not import server application,
  domain, infrastructure, or presentation modules.
- Public error responses must not contain source text, provider messages, stack
  traces, credentials, or connection strings.
- Source and translated text must never be written to PostgreSQL or logs.
- New configuration belongs in `Settings` with validation and a documented
  default; production-only requirements must fail safely.

If a change crosses one of these boundaries, explain why in the pull request and
consider an ADR.

## Tests and documentation

- Add a test with each behavior change. Prefer a unit test with fake ports; add an
  integration test when the behavior depends on PostgreSQL, Redis, or HTTP.
- Keep the default test run free of live provider calls.
- Update the relevant document when behavior, configuration, endpoints, security
  controls, or performance claims change.
- Performance and security claims must come from a repeatable command. Do not
  add unmeasured numbers to the README or CV notes.
- Record material design decisions in `docs/adr/` using the next four-digit
  number and the existing template.

## Pull requests

- Keep the change focused and describe the problem before the solution.
- Include the commands you ran and their results.
- Note any behavior that could not be verified, and why.
- Update `CHANGELOG.md` under `Unreleased` for user-visible changes.
- Do not include generated build output, caches, or secrets.
- Be responsive to review comments; maintainers may ask for a smaller change.

## Commit style

Use a short imperative subject, optionally with a conventional prefix such as
`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, or `chore:`. Explain the reason in
the body when the change is not obvious.

## License of contributions

By submitting a contribution, you agree that it is licensed under the
[MIT License](LICENSE), the same license as the project. Do not contribute code
you cannot license under these terms.
