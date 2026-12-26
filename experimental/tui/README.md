# Experimental TUI

TUI was parked in v0.2.0; it is not shipped in the wheel or the release bundle.

Why: Textual added bundle size and caused the PyInstaller lazy-import bug
class, including the `textual.widgets._tab_pane` startup failure. The CLI is
the default surface.

Restore:

1. Move `experimental/tui/` back to `src/cmodel/tui/`.
2. Re-add `textual` to `[project].dependencies` in `pyproject.toml`.
3. Re-add the Textual collection step in `cml.spec`.

Tests under `experimental/tui/tests/` are not collected by pytest because
`testpaths` is `["tests"]`. Run them against the current Python after
restoring the TUI:

```sh
PYTHONPATH=. uv run --with textual --with pytest-asyncio \
  pytest -q experimental/tui/tests
```
