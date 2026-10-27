## Summary

Describe the problem and the smallest useful change.

## Related issue

Closes #

## What changed

- 

## Verification

List the commands you ran and their results.

```text
uv run ruff check src tests migrations scripts
uv run mypy src tests
uv run pytest --cov --cov-branch --cov-report=term-missing
uv run bandit -c pyproject.toml -r src
uv run pip-audit --progress-spinner off
```

## Checklist

- [ ] Tests cover the new or changed behavior.
- [ ] Domain and application code import no framework or vendor modules.
- [ ] The CLI still imports no server modules.
- [ ] No translation text, credentials, or tokens are logged or persisted.
- [ ] Public errors remain stable and do not leak internal details.
- [ ] Configuration changes are documented with safe defaults.
- [ ] User-visible changes are added to `CHANGELOG.md`.
- [ ] Performance or security claims come from a repeatable command.
- [ ] I have read `CONTRIBUTING.md`.

## Not verified

State anything you could not test locally and why. Do not claim unverified
behavior.
