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
`dist/cml/` and `dist/cml-linux-x86_64-0.3.0.zip`.

`scripts/perf_gate.py` enforces startup, spawn, parse, and bundle budgets
with 20 percent slack. The host-load guard refuses loaded hosts unless
`--allow-loaded` is passed. Loaded results are not acceptance evidence.

Build the documentation site and metrics after building the bundle:

```sh
uv run python scripts/build_site.py
uv run python scripts/collect_build_metrics.py
uv run python scripts/render_metrics_svg.py
```

The TUI is parked under `experimental/tui/` and is not shipped.
CM sources and tests are archived under `.internal/experimental/cm/`; they are
not imported, packaged, or run in CI. The import package is `cmodel`; the CLI
binary remains `cml`.
