# Release Process

TranslaGuard uses Semantic Versioning and Keep a Changelog. A release is a
maintainer action; this repository has not published one yet.

## 1. Versioning

- **MAJOR:** incompatible API, CLI contract, configuration, or data-format change.
- **MINOR:** backward-compatible feature or a new documented capability.
- **PATCH:** backward-compatible fix, documentation correction, or security fix.

The version lives in `pyproject.toml`. The CLI and API expose the same version
family. A breaking change to `/api/v1` requires a new API version rather than a
silent change.

## 2. Pre-release checklist

1. `main` is green in CI:
   - Ruff, mypy, and the full test suite with coverage;
   - PostgreSQL migrations, drift check, and integration tests;
   - Docker Compose checks and the production image build;
   - web lint, build, and Playwright flows;
   - Bandit, pip-audit, Gitleaks, and Trivy.
2. `uv lock --check` succeeds and the lock file is committed.
3. `uv run python scripts/benchmark_warm_cache.py --iterations 200` passes and the
   result is recorded if performance claims changed.
4. Migrations apply cleanly from the previous release and `alembic check` passes.
5. `render.yaml` validates against the Render schema and the deployment guide is
   current.
6. The README status table, roadmap, security document, and changelog are
   accurate. Do not mark a live feature or measurement as complete before it is
   verified.
7. There is no license ambiguity: the repository is MIT licensed and
   `pyproject.toml` matches.
8. A live smoke test has been performed, or the release notes explicitly state
   that hosted verification is still pending.

## 3. Prepare the release

1. Move the relevant `Unreleased` entries in `CHANGELOG.md` under the new version
   and date.
2. Update `version` in `pyproject.toml`.
3. Run `uv lock` if the version change affects the lock metadata, then rerun the
   quality gates.
4. Commit with a message such as `chore: release v0.1.0`.
5. Create an annotated tag:

   ```powershell
   git tag -a v0.1.0 -m "TranslaGuard v0.1.0"
   git push origin main
   git push origin v0.1.0
   ```

6. Create a GitHub release from the tag. Use the changelog section as the release
   notes. Attach build artifacts only if they were produced from the tagged
   commit.

Pushing and tagging are not automated. Do not push a release tag before the
pre-release checklist is complete.

## 4. Container images

The Dockerfile builds a production image locally and in CI, but no registry
publication is configured. If images are published later:

- tag with the version and the commit SHA;
- never publish an image built from a dirty working tree;
- run the Trivy image scan before publishing;
- document the immutable tag in the release notes.

## 5. Database changes

A release that changes the schema follows the expand/contract process in
[the deployment guide](deployment.md) and [the runbook](runbook.md). Apply the
migration through the manual workflow. A release tag does not apply migrations by
itself.

## 6. Post-release verification

1. Confirm the Render deploy uses the tagged commit.
2. Check `/health/live`, `/health/ready`, `/openapi.json`, and the web root.
3. Run one browser flow and one CLI flow against the hosted instance.
4. Record cold-start and live latency in the runbook's deployment log.
5. Verify the changelog and release notes contain no unverified claims.

## 7. Hotfixes

Create a patch release from `main` with the smallest safe fix. If the fix
involves a secret, rotate it first and follow the incident steps in the runbook.
Do not rewrite released tags; publish a new patch version instead.

## 8. Rollback

Application rollback uses Render's previous successful deploy. Schema rollback is
not automatic: use a corrective forward migration or restore a Neon branch, as
described in the runbook. A bad release is not a reason to run a destructive
Alembic downgrade against production data.
