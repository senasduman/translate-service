# ADR-0011: Run production migrations outside the free web service

- Status: Accepted
- Date: 2026-10-27

## Context

The free Render web-service plan does not support a pre-deploy command; Render
requires a paid service for that feature. The service still needs schema changes
before code that depends on them is deployed. Running migrations in the container
start command would couple every restart and cold start to a schema write,
execute once per instance if the service is ever scaled, and make a failed
migration take down the application.

Running migrations from a developer machine works, but it hides the step in
tribal knowledge and depends on an individual's local credentials and network.

## Decision

- Migrations run in a dedicated GitHub Actions workflow
  (`.github/workflows/migrate.yml`) triggered manually with
  `workflow_dispatch`.
- The operator must type `migrate` in the confirmation input. Any other value
  skips the job, so an accidental click does not change the schema.
- The job runs with `uv sync --locked --no-dev`, reads `DATABASE_URL` from the
  GitHub `production` environment secret, and executes `alembic current`,
  `alembic upgrade head`, `alembic current`, and `alembic check`.
- A `database-migration` concurrency group serializes runs and does not cancel an
  in-progress migration.
- Deployment ordering is explicit: additive migration first, then the code that
  uses it. Destructive changes follow expand/contract: stop reading the old
  shape, deploy, observe, then remove it in a later migration.
- Render keeps `autoDeployTrigger: checksPass`, so an application deploy starts
  only after CI, but the migration itself is always a separate, auditable action.
- The README, deployment guide, and runbook document the ordering and the
  rollback limits. Alembic downgrades are not treated as a production rollback
  strategy when they would delete user or session data.

## Consequences

- The schema step is visible in the Actions history and uses the same locked
  dependency set as every other CI job.
- A deploy can be blocked on a forgotten migration. The runbook makes the order
  explicit, and `alembic check` catches drift after the fact.
- The workflow needs a long-lived database credential in a GitHub environment.
  Scope the environment to the `main` branch, require reviewers if the repository
  is shared, and rotate the credential with the Neon password.
- A migration that exceeds the workflow timeout or loses connectivity can leave a
  partially applied revision. Recovery requires a Neon branch/restore or a
  corrective forward migration; the runbook documents both.
- GitHub Actions and Render are separate control planes. An operator can deploy
  code before migrating; the guide warns about it, but the system does not
  enforce the order automatically.

## Alternatives considered

- **Render pre-deploy command:** the intended hosting feature, but it requires a
  paid service plan and the project's constraint is no payment method. Rejected.
- **Run `alembic upgrade head` in the container start command:** rejected because
  every restart and cold start would attempt a schema write, multiple instances
  would race, and a failed migration would prevent the process from starting.
- **Run migrations from a local machine only:** rejected because it is
  undocumented, unreproducible for other operators, and depends on a personal
  shell history and credential.
- **Automatic migration on every push to `main`:** rejected because a schema
  change can require a deliberate ordering decision. An explicit confirmation is
  a cheap guard against applying a migration that was merged before its
  compatibility plan was ready.
- **Render cron job:** would still require a separate scheduler and credentials,
  and would not add ordering guarantees over the workflow. Rejected for now.
