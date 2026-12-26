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
`dist/cml/` and `dist/cml-linux-x86_64-0.1.0.zip`.

`scripts/perf_gate.py` enforces startup, spawn, parse, TUI, and bundle budgets
with 20 percent slack. The host-load guard refuses loaded hosts unless
`--allow-loaded` is passed. Loaded results are not acceptance evidence.

See `docs/design/python-scripting.md` for the 0.2 library pivot design.
