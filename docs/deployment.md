# Deployment Guide

This guide describes the free-tier deployment of TranslaGuard on Render with Neon
PostgreSQL, Upstash Redis, Cloudflare Turnstile, and the Gemini Developer API. It
targets a portfolio deployment that never attaches a payment method.

> [!IMPORTANT]
> The deployment artifacts in this repository (`render.yaml`, the migration
> workflow, and the Docker image) are implemented and verified locally. A live
> deployment has **not** been performed yet because no provider accounts or
> credentials were available. The steps below are reproducible instructions, not
> a record of a completed deployment. Update
> [the runbook](runbook.md) with observed cold-start and smoke-test results after
> the first real deployment.

## 1. Target topology

| Responsibility | Service | Free-tier constraint |
| --- | --- | --- |
| API and web container | Render Free Web Service | Sleeps after inactivity; 512 MB RAM; one shared CPU; cold start |
| PostgreSQL | Neon Free | Storage and compute-hour limits; project may scale to zero |
| Cache, locks, and limits | Upstash Redis Free | Command, storage, and bandwidth limits |
| Registration challenge | Cloudflare Turnstile Free | Reduces automated abuse; does not prove identity |
| Translation | Gemini Developer API Free Tier | Per-model RPM/TPM/daily quotas; free-tier data-use terms |
| CI and migrations | GitHub Actions | Standard hosted runners |

The service is one container and one Uvicorn worker. Do not scale the free
service horizontally: the encrypted cache, token buckets, and refresh-session
locks already live in Redis/PostgreSQL, but a single worker keeps memory use
inside the free plan.

## 2. Cost guardrails

- Create the Render service without a payment method. When a free workspace
  reaches a billable limit, Render suspends the service instead of charging it.
- The application also bounds provider spend: per-user and global
  provider-attempt budgets default to 100 attempts/day/user and 500 attempts/day
  globally. Change them only with a deliberate cost decision.
- Gemini quotas are provider-side. A quota error is mapped to
  `503 TRANSLATION_PROVIDER_QUOTA_EXHAUSTED` and is not retried.
- Free services have no production SLA. Describe the result as a portfolio demo,
  not a production translation platform.

## 3. Prerequisites

- The repository pushed to GitHub. Render reads `render.yaml` from the branch it
  deploys, so the file must exist on that branch.
- A Render account, a Neon account, an Upstash account, a Cloudflare account, and
  a Gemini API key.
- A local checkout with `uv` for key generation and optional manual migrations.
- The CLI extra only if you want to smoke-test the hosted API from a terminal.

## 4. Create the managed services

### 4.1 Neon PostgreSQL

1. Create a Neon project and database.
2. Copy the **direct** connection string (not the `-pooler` endpoint) from the
   Neon dashboard. The single free Render instance does not need connection
   pooling, and the direct endpoint avoids PgBouncer prepared-statement
   compatibility questions.
3. Convert the driver prefix and require TLS:

   ```text
   postgresql+asyncpg://<user>:<password>@<host>/<database>?ssl=require
   ```

   Neon normally prints `postgresql://...?sslmode=require`. SQLAlchemy's asyncpg
   dialect expects `ssl=require`, so replace both the prefix and the query
   parameter. Do not paste the Neon URL with `sslmode=` into `DATABASE_URL`.

Store the result as `DATABASE_URL` in Render and in the GitHub `production`
environment (see section 6).

### 4.2 Upstash Redis

1. Create a Redis database in the region closest to the Render service
   (Frankfurt for the checked-in blueprint).
2. Copy the TLS connection string, which uses the `rediss://` scheme:

   ```text
   rediss://default:<password>@<host>:6379
   ```

3. Store it as `REDIS_URL` in Render.

The cache is best-effort, but the rate limiter and cache-miss lock fail closed.
If Upstash is unreachable, translations return `503` rather than bypassing
quota and stampede protection. `/health/ready` reports Redis as unavailable.

### 4.3 Cloudflare Turnstile

1. Create a Turnstile widget for the Render hostname, for example
   `translaguard.onrender.com`, and for any custom domain.
2. Copy the **site key** (public, embedded in the browser bundle) and the
   **secret key** (server-only).
3. Set `VITE_TURNSTILE_SITE_KEY` to the site key and `TURNSTILE_SECRET_KEY` to
   the secret.
4. Set `TURNSTILE_EXPECTED_HOSTNAME` to the hostname without a scheme, for
   example `translaguard.onrender.com`. Production settings reject an empty
   value.
5. Keep the default `TURNSTILE_EXPECTED_ACTION=register`. Test and production
   widgets must be separate.

Registration is web-only because it requires the browser challenge. The CLI
supports login, translation, languages, usage, and logout only.

### 4.4 Gemini

1. Create a Gemini API key in Google AI Studio.
2. Set `GEMINI_ENABLED=true` and `GEMINI_API_KEY` in Render.
3. Keep `GEMINI_MODEL=gemini-3.8-flash` unless that model is unavailable for
   your account. The model name is configuration; changing it does not change
   the provider port or the response contract.
4. Review the current Free Tier quotas and data-use terms. Free-tier content may
   be used by Google to improve its products, and the web UI warns users not to
   submit secrets or personal data.

### 4.5 Signing and cache keys

Generate Ed25519 signing keys and two independent 32-byte cache keys:

```powershell
uv run python scripts/generate_dev_keys.py
```

The command prints `.env`-safe values. The PEM values use literal `\n` escapes
inside quotes; when pasting into the Render dashboard, replace `\n` with real
line breaks. The `CACHE_HMAC_KEY` and `CACHE_ENCRYPTION_KEY` values are copied
unchanged and must differ.

Never commit these values, paste them into an issue, or reuse the local
development keys. Rotating either cache key invalidates existing cache entries;
they expire within the cache TTL. Rotating the JWT key pair invalidates access
tokens immediately but not opaque refresh sessions.

## 5. Apply the Render Blueprint

1. In Render, choose **New > Blueprint** and connect this repository.
2. Select the branch that contains `render.yaml` (normally `main`).
3. Render creates the `translaguard` free Docker web service and prompts for
   every `sync: false` value.
4. Fill the values from sections 4.1–4.5. `VITE_TURNSTILE_SITE_KEY` is public and
   also reaches the Docker build, because Render exposes service environment
   variables as build arguments. Do not put the Turnstile secret or any other
   secret in a `VITE_*` variable.
5. Confirm the health check path is `/health/live`.

The checked-in blueprint sets:

| Variable | Value or source |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `LOG_LEVEL` | `INFO` |
| `WEB_DIST_PATH` | `/app/web` |
| `REFRESH_COOKIE_SECURE` | `true` |
| `DATABASE_URL` | Neon direct URL, `sync: false` |
| `REDIS_URL` | Upstash `rediss://` URL, `sync: false` |
| `CACHE_HMAC_KEY`, `CACHE_ENCRYPTION_KEY` | Generated, `sync: false` |
| `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY` | Generated PEM, `sync: false` |
| `TURNSTILE_ENABLED` | `true` |
| `TURNSTILE_SECRET_KEY` | Cloudflare secret, `sync: false` |
| `TURNSTILE_EXPECTED_HOSTNAME` | Render or custom hostname, `sync: false` |
| `VITE_TURNSTILE_MODE` | `live` |
| `VITE_TURNSTILE_SITE_KEY` | Cloudflare site key, `sync: false` |
| `GEMINI_ENABLED` | `true` |
| `GEMINI_API_KEY` | AI Studio key, `sync: false` |
| `DECISION_ENABLED` | `false` |

The experimental Ollaya decision lab is not deployed: it needs a local model
backend. Production validation rejects an enabled lab without its API key and
base URL.

The Dockerfile honors Render's `PORT` variable (10000 by default) and falls back
to 8000 for local image runs. Only one Uvicorn worker runs so the free instance
stays inside its memory limit.

Do **not** use a Render pre-deploy command for migrations: that feature is
available for paid services only. Use the workflow in section 6.

## 6. Apply migrations before the first deploy

The schema must exist before users can register. Run the **Database migration**
workflow (`.github/workflows/migrate.yml`) from the GitHub Actions tab:

1. Create a GitHub environment named `production` and add a `DATABASE_URL`
   secret that contains the same Neon URL configured in Render.
2. Run the workflow with the confirmation input `migrate`. Any other value skips
   the job without touching the database.
3. The workflow prints the current revision, runs `alembic upgrade head`, then
   verifies the head and runs `alembic check`.

The workflow uses `uv sync --locked --no-dev`, so it needs only runtime
dependencies. It is serialized with a `database-migration` concurrency group.

For a local run against the hosted database:

```powershell
$env:DATABASE_URL = "postgresql+asyncpg://<user>:<password>@<host>/<database>?ssl=require"
uv run alembic upgrade head
uv run alembic check
```

Migration ordering rules:

- **Expand first:** add tables or nullable columns, apply the migration, then
  deploy code that uses them.
- **Contract last:** remove old columns or behavior only after every running
  instance no longer uses them.
- Never run `alembic downgrade` against production data unless the migration is
  explicitly reversible without data loss. The authentication downgrade removes
  user and session rows.

## 7. Deploy and smoke test

The blueprint uses `autoDeployTrigger: checksPass`, so a push to `main` deploys
only after GitHub Actions succeeds. After the first deploy:

1. `GET https://<hostname>/health/live` returns `{"status":"ok"}`.
2. `GET https://<hostname>/health/ready` returns `200` with PostgreSQL and Redis
   both `available`.
3. `GET https://<hostname>/` serves the compiled React application.
4. `GET https://<hostname>/openapi.json` returns the versioned schema.
5. Register in the browser with Turnstile, sign in, translate a harmless
   sentence, and confirm cache/latency/usage indicators.
6. Run the CLI against the hosted origin:

   ```powershell
   uv run translaguard login --username <name> --base-url https://<hostname>
   uv run translaguard translate "Hello, world." --to tr --base-url https://<hostname>
   uv run translaguard usage --base-url https://<hostname>
   ```

7. Record the observed cold-start time, first live translation latency, and any
   provider quota responses in [the runbook](runbook.md). Do not claim a
   cold-start number before it is measured.

## 8. Updating and rollback

- Code changes follow the same flow: merge to `main`, CI passes, Render deploys.
- A schema change requires the migration workflow **before** the deploy that
  depends on it. For an expand/contract change, deploy the compatible code first
  when the migration is purely additive.
- If an application deploy is bad, use Render's rollback to the previous
  successful deploy. Alembic downgrades are not a rollback strategy for data.
- If a migration is bad, stop, take a Neon branch or backup, and write a
  corrective forward migration. See [the runbook](runbook.md).

## 9. Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| Build fails: `VITE_TURNSTILE_SITE_KEY is required` | Live site key missing at build time | Set `VITE_TURNSTILE_SITE_KEY` before deploying |
| Deploy fails health check | Invalid configuration or app crash | Check Render logs for a sanitized startup error; a missing or malformed secret fails startup |
| `/health/ready` returns 503 | Neon or Upstash unreachable | Check connection strings, TLS parameters, provider status, and free-tier limits |
| Registration returns `503` | Turnstile secret or hostname mismatch | Verify `TURNSTILE_SECRET_KEY` and `TURNSTILE_EXPECTED_HOSTNAME` |
| Translation returns `503` | Gemini disabled, key rejected, quota exhausted, or Redis limiter down | Check logs, quota dashboard, and `/health/ready` |
| First request times out | Render free service was asleep | Retry after the instance wakes; this is a cold start, not a cache miss |
| Login fails after a deploy | JWT key pair changed or mismatched | Verify the private and public PEM values belong to the same pair |

## 10. Teardown

Delete the Render service, the Neon project, the Upstash database, the Turnstile
widget, and the Gemini API key. Removing the Neon project deletes users,
refresh sessions, and metadata-only usage rows. Removing Upstash deletes cached
translations and rate-limit counters. The repository keeps no copy of either.

## 11. Local verification status

The following checks were run locally on 2026-10-27:

- `render.yaml` validated against the published Render Blueprint JSON schema.
- The GitHub Actions workflow files parse as YAML.
- The production Docker image built successfully from the checked-in
  `Dockerfile` (image ID `sha256:e351f458…`). The runtime stage applies Debian
  security updates available at build time; the resulting image reports OpenSSL
  3.0.22.
- A Trivy 0.76.1 image scan for HIGH and CRITICAL vulnerabilities and secrets
  exited 0 with no findings after the Debian security update. Before the update,
  the same scan reported 39 fixed findings in base packages (`libssl3`,
  `openssl`, `perl-base`, `libgnutls30`, `libkrb5`, `libpcre2`, and `libcap2`).
- Alembic applied revisions `0001` through `0003` inside the image against a
  local PostgreSQL 18 instance, using the same image that is deployed.
- The image served `/health/live`, `/health/ready`, `/`, and `/openapi.json` with
  `200` responses, and the full authentication flow worked against it:
  registration, `GET /auth/me`, usage, login, refresh, and logout returned
  success; duplicate registration returned `409`, a wrong password returned
  `401`, and refresh and `/auth/me` returned `401` after logout.
- Translation returned the documented `503 TRANSLATION_UNAVAILABLE` because
  Gemini was disabled for the smoke test, which confirms the authenticated
  failure contract without consuming provider quota.
- A container started with `PORT=9000` bound Uvicorn to port 9000, confirming the
  Render port contract.
- The CLI ran against the same container: login with `--password-stdin`, `usage
  --json`, and `languages` succeeded; `translate` returned exit code 7 with the
  documented `TRANSLATION_UNAVAILABLE` problem because Gemini was disabled; and
  `logout` removed the keyring entry, after which `usage` returned exit code 3.
  Inspecting the OS keyring showed only `version`, `username`, and
  `refresh_token`; no access token or password was stored.

Not verified:

- No live provider credentials were available, so sections 4–7 remain
  instructions rather than verified results.
- Render cold start, hosted latency, Turnstile, Neon, Upstash, and Gemini
  behavior have not been observed on the hosted deployment.
- Cloudflare's always-pass Turnstile test secret returns no `action` field, while
  the server requires `TURNSTILE_EXPECTED_ACTION`; the registration success path
  cannot be exercised with test keys and returned `400`. The web widget is
  configured with `action="register"`, matching the server default, but a real
  widget verification remains part of the first live deployment.
- The CI runs the image build and image scan on GitHub-hosted runners; the local
  run above does not prove the hosted pipeline is green.
