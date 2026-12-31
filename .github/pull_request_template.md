## Summary

What changed and why? Link the issue this addresses.

## Validation

- [ ] `uv sync --locked --all-groups`
- [ ] `uv run ruff check .`
- [ ] `uv run mypy --strict`
- [ ] `uv run pytest -q`
- [ ] `uv build --wheel` when packaging changes

## Review checklist

- [ ] Public API or CLI changes include tests and documentation.
- [ ] `CHANGELOG.md` is updated under `Unreleased` when users will notice.
- [ ] No secrets, `.env`, generated artifacts, or `/tmp` files are staged.
- [ ] Security-sensitive changes follow `SECURITY.md`.
