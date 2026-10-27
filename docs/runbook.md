# Operations Runbook

This runbook covers the free-tier deployment described in
[the deployment guide](deployment.md). It records how to check, deploy, recover,
and revoke safely.

> [!NOTE]
> No live deployment exists yet, so the cold-start and recovery timings below are
> procedures and expectations, not measurements. Record observed values in the
> "Deployment log" table at the end after the first deployment.

## 1. Service map

| Component | Provider | Failure impact |
| --- | --- | --- |
| API, web assets, CLI target | Render Free Web Service | Whole service unreachable |
| Users, refresh sessions, usage metadata | Neon PostgreSQL | Authentication and readiness fail; translation cannot authenticate |
| Cache, rate limits, cache-miss locks | Upstash Redis | Readiness fails; translation fails closed with `503` |
| Registration challenge | Cloudflare Turnstile | New registration fails closed; login and translation continue |
| Translation | Gemini Developer API | Translation fails with `503`; health stays green |
| CI and migrations | GitHub Actions | No deploy or schema change; the running service is unaffected |

There is no central TranslaGuard service: each deployment owns its users,
credentials, cache, and provider account.

## 2. Health checks

| Endpoint | Meaning | Expected |
| --- | --- | --- |
| `/health/live` | The HTTP process can answer | `200 {"status":"ok"}` |
| `/health/ready` | PostgreSQL `SELECT 1` and Redis `PING` succeed | `200` with both `available`, or `503` with only the failed dependency marked `unavailable` |

`/health/live` deliberately does not check databases or Gemini. A dependency
outage must not cause Render to restart a healthy process. Gemini is not part of
readiness because translation is an authenticated user action, not a liveness
requirement.

Every response includes `X-Request-ID`. Logs contain one JSON completion record
with the request ID, method, route template, status, and duration. They do not
contain bodies, query strings, or client headers. Use the request ID to correlate
a user report with Render logs.

## 3. Cold start

Render free web services sleep after a period of inactivity. The first request
after sleep waits for the container and application to start.

1. Open `/health/live` and retry until it returns `200`.
2. Measure from the first request to the first `200`; record it in the deployment
   log.
3. Do not count cold-start latency in warm-request or cache-hit performance
   claims.
4. Do not "fix" a cold start by adding a second instance; the free plan has one
   instance and a second one increases memory pressure.

The web UI already displays a cold-start notice. If the first request returns
`502` or `503`, wait and retry once or twice before treating it as an incident.
Persistent failure after a minute is an incident (section 5.1).

## 4. Deploy procedure

### 4.1 Before merging

- CI passes: Ruff, mypy, tests, branch coverage, CLI smoke test, benchmark smoke
  test, migrations, integration tests, Docker Compose checks, web build and
  Playwright flows, Bandit, pip-audit, Gitleaks, and Trivy.
- The change does not log translation text or credentials.
- Any new environment variable is added to `render.yaml` as `sync: false` if it
  is secret, and documented in the deployment guide.
- A schema change has a forward migration and a plan for the old code.

### 4.2 Schema changes

1. Prefer expand/contract: add nullable columns or new tables first.
2. For an additive change, apply the migration before deploying the code that
   uses it.
3. For a destructive change, deploy code that no longer reads the old shape,
   observe for a release, then remove it in a later migration.
4. Run the **Database migration** workflow with the confirmation input
   `migrate`. It runs `alembic upgrade head` and `alembic check`.
5. If the workflow fails, do not deploy. Follow section 5.6.

### 4.3 Deploy and verify

1. Merge to `main`. Render deploys after CI checks pass.
2. Watch the Render deploy log for a successful health check on `/health/live`.
3. Check `/health/ready`.
4. Check `/` and `/openapi.json`.
5. Register or log in, translate one harmless sentence, and read `/api/v1/usage`.
6. If the deploy is bad, roll back in Render to the previous successful deploy
   (section 5.7).

## 5. Incident playbooks

### 5.1 Service unreachable or repeated 502/503

1. Check Render status and the service event log.
2. If the service is asleep, follow section 3.
3. If the deploy is failing, read the build log. A configuration error fails
   startup with a sanitized message; compare the Render environment variables
   with the deployment guide.
4. If the container is running but `/health/live` fails, the process is unhealthy.
   Restart the service and inspect the last startup log lines.
5. If only `/health/ready` fails, continue with 5.2 and 5.3.

### 5.2 PostgreSQL unavailable

Symptoms: readiness `503` with `postgres: unavailable`; login/registration fail;
translation requests fail authentication.

1. Check the Neon dashboard for project status, compute wake-up, storage, and
   compute-hour limits.
2. Verify `DATABASE_URL` still uses `postgresql+asyncpg://` and
   `?ssl=require`.
3. Do not switch to a local SQLite fallback; none exists by design.
4. If the database was restored or branched, apply `alembic upgrade head` and
   verify `alembic current`.
5. Users may need to sign in again if sessions were lost with the database.

### 5.3 Redis unavailable

Symptoms: readiness `503` with `redis: unavailable`; translation returns `503`
even though Gemini is healthy.

1. Check Upstash status, database limits, and the `rediss://` URL.
2. Redis is a hard dependency for rate limits and the cache-miss lock. The
   service intentionally fails closed instead of calling Gemini without quota
   and stampede protection.
3. After recovery, no data repair is needed. Cache entries are best-effort and
   expire; rate-limit counters reset with the outage.
4. Never disable the limiter to "restore service" during an incident.

### 5.4 Gemini or quota failure

Symptoms: translation returns `503`; readiness stays `200`; usage rows record a
provider outcome.

1. Distinguish a quota error (`TRANSLATION_PROVIDER_QUOTA_EXHAUSTED`, not
   retried) from a transient provider failure (bounded retries, then `503`).
2. Check the Gemini quota dashboard and the key's project.
3. Rotate the key only if it is rejected or leaked, then update
   `GEMINI_API_KEY` in Render and redeploy. Rotating a valid key during a quota
   outage does not add quota.
4. Keep `GEMINI_ENABLED=true` only while translation is intended. Setting it to
   `false` returns a stable `503 TRANSLATION_UNAVAILABLE` and stops provider
   attempts.

### 5.5 Turnstile outage

Symptoms: registration fails; login still works.

Turnstile is fail-closed for new registration, as intended. Do not disable
`TURNSTILE_ENABLED` in production: settings reject that configuration. Wait for
Cloudflare recovery or verify the widget hostname and secret. Existing users can
still log in and translate.

### 5.6 Migration failure

1. Read the workflow log and the failing revision.
2. Query the live revision with `uv run alembic current` using the production
   `DATABASE_URL` from a trusted machine.
3. Do not run `downgrade` blindly. Authentication downgrades delete users and
   sessions, and some changes are not reversible without data loss.
4. If the migration partially applied, restore a Neon branch or point-in-time
   backup, or write a corrective forward migration after inspecting the schema.
5. Deploy only after `alembic current` matches the expected head and
   `alembic check` reports no new operations.

### 5.7 Bad application deploy

Use Render's rollback to redeploy the previous successful commit. Because
migrations are forward-only, rollback is safe only when the previous code is
compatible with the current schema. If it is not, fix forward instead.

### 5.8 Suspected credential leak

Act in this order:

1. **Contain:** remove the exposed value from the provider and from Render.
2. **Rotate the JWT pair:** generate a new Ed25519 pair, update both values, and
   redeploy. Every access token signed with the old key becomes invalid
   immediately. Opaque refresh sessions still work and will issue tokens signed
   with the new key.
3. **Revoke refresh sessions** when the leak could include a refresh token:

   ```sql
   UPDATE refresh_sessions
   SET revoked_at = now()
   WHERE revoked_at IS NULL;
   ```

   For one user, add `AND user_id = '<uuid>'`. To disable an account as well:

   ```sql
   UPDATE users
   SET status = 'disabled', updated_at = now()
   WHERE username = '<username>';
   ```

4. **Rotate cache keys** if the cache encryption or HMAC key leaked. Existing
   entries become unreadable misses and expire within the TTL.
5. **Rotate provider and infrastructure credentials:** Gemini API key,
   Turnstile secret, Neon password, and Upstash password/token. Update Render and
   the GitHub `production` environment secret.
6. **Check history:** Gitleaks runs in CI with full history. If a real secret was
   committed, rotate it even if the commit was later removed; history remains.
7. **Review logs:** request IDs, statuses, and metadata outcomes are available;
   request bodies and translation text are not logged by design.
8. **Notify users** if account data or sessions were exposed.

Residual window: an already-issued access token is valid for up to 15 minutes
after a per-user disable. Rotating the JWT pair closes that window for everyone
at the cost of forcing all clients to refresh or sign in.

### 5.9 Lost administrative access

- Render: recover the GitHub account or workspace owner access. There is no
  in-application admin role.
- Neon/Upstash: use provider account recovery. Losing the database means losing
  users and sessions; losing Redis only loses cache and counters.
- Gemini: create a new key under the same or a new Google project and update
  Render.

## 6. Secret rotation

| Secret | Rotation effect | Procedure |
| --- | --- | --- |
| `JWT_PRIVATE_KEY` / `JWT_PUBLIC_KEY` | All access tokens invalid immediately; refresh sessions survive | Generate a pair, update both together, redeploy, verify login |
| Refresh sessions | All users must sign in again | `UPDATE refresh_sessions SET revoked_at = now()` |
| `CACHE_HMAC_KEY` / `CACHE_ENCRYPTION_KEY` | Cache entries become misses; no user-visible failure | Generate two new keys, update both, redeploy |
| `GEMINI_API_KEY` | In-flight provider calls fail; new calls use the new key | Create key, update Render, redeploy |
| `TURNSTILE_SECRET_KEY` | Registration fails until both sides match | Rotate in Cloudflare, update Render, test registration |
| Neon password / `DATABASE_URL` | Authentication fails until updated | Rotate in Neon, update Render and GitHub environment secret, redeploy |
| Upstash password / `REDIS_URL` | Translation fails closed until updated | Rotate in Upstash, update Render, redeploy |

Rotate one category at a time and verify `/health/ready` plus one user flow after
each change.

## 7. Backup and restore

- **What exists:** users, password hashes, refresh-session hashes and metadata,
  and metadata-only translation usage. Source and translated text are never
  stored in PostgreSQL.
- **Neon:** use the provider's point-in-time restore or create a branch before a
  risky migration. Neon free-plan retention is limited; check the current plan.
- **Redis:** no backup is required. Cache entries are encrypted and expire; rate
  limit counters are intentionally ephemeral.
- **Test restore:** restore into a Neon branch, point a staging configuration at
  it, run `alembic current` and a login/translation smoke test. Never test a
  restore against the live database.
- **After restore:** confirm the schema head and that users can authenticate. A
  restore to an older point may reuse rotated refresh tokens; revoke all sessions
  if that matters.

## 8. Free-tier limits

- Render: one free instance, 512 MB RAM, shared CPU, sleep after inactivity, no
  pre-deploy command, no persistent disk. The app uses one worker.
- Neon: storage and compute-hour limits; the project may scale to zero.
- Upstash: command, storage, and bandwidth limits. The cache and limiter use
  short-lived keys.
- Gemini: per-model request, token, and daily quotas. Provider budgets cap
  application-side attempts before the provider quota is reached.
- Turnstile: free widget; no SLA.

If limits are reached, the service is suspended or returns `503`; it does not
silently fall back to another provider.

## 9. Scheduled maintenance

- Review dependency advisories monthly and run `uv lock --upgrade` deliberately,
  then the full verification suite.
- Review Gemini model availability and quota changes.
- Review Neon and Upstash usage against free-tier limits.
- Confirm CI security scans are green and rerun a full-history Gitleaks scan
  after any history rewrite.
- Re-run the warm-cache benchmark after changes to cache, limiter, or application
  code.

## 10. Deployment log

Fill this table after the first real deployment. Until then, leave it empty
rather than inventing values.

| Date | Commit | Cold start | First live translation | Notes |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |
