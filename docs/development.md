# Development

Requires Python 3.14 and `uv`.

```sh
uv sync
uv run pytest -q
uv run ruff check .
uv run mypy --strict
./scripts/build.sh
```

The bundle is a PyInstaller one-directory build. `scripts/build.sh` writes
`dist/cml/` and `dist/cml-linux-x86_64-0.2.2.zip`.

`scripts/perf_gate.py` enforces startup, spawn, parse, and bundle budgets
with 20 percent slack. The host-load guard refuses loaded hosts unless
`--allow-loaded` is passed. Loaded results are not acceptance evidence.

TUI was moved to `experimental/tui/` in v0.2.0. To restore: move it back to
`src/cml/tui/`, re-add `textual` to dependencies, re-add the collect step in
`cml.spec`.
