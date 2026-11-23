## Summary

<!-- What does this change and why? Link the task or issue. -->

## Checklist

- [ ] Tests cover the change (and fail without it).
- [ ] `uv run ruff check . && uv run ruff format --check .`
- [ ] `uv run mypy --strict src && uv run lint-imports`
- [ ] `uv run pytest -q` (plus focused tests for the touched area).
- [ ] Docs updated when behaviour or configuration changed.
- [ ] No secrets, real personal data or absolute home paths.
