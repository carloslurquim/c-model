<div align="center">

<img src="docs/banner.png" alt="C-Model banner">

# C-Model

Linux CLI and `cmodel` library for local AI, sandboxed Python, and scheduled automation.

[![CI](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml/badge.svg)](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/carloslurquim/c-model?color=2563EB)](https://github.com/carloslurquim/c-model/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-2563EB)](LICENSE)

</div>

C-Model provides two ways to work with local Ollama models: the `cml` command-line
interface and the importable `cmodel` Python library. It adds a sandbox runner for
Python scripts, SQLite-backed scheduling, configuration, diagnostics, and a small
set of experimental integrations that are off by default.

The repository contains the project documentation. Start with the
[documentation index](docs/README.md).

## Install

Download the Linux CLI from [GitHub Releases](https://github.com/carloslurquim/c-model/releases/latest):

```sh
unzip cml-linux-x86_64-0.3.0.zip
cd cml
./cml --version
```

C-Model is not published to PyPI. For source work, install Python 3.14 and
[uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run cml --version
```

To install the library from this checkout, run `uv pip install .`.

## First commands

These commands do not require Ollama:

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
```

With Ollama running, ask a model:

```sh
cml ask "Explain Landlock briefly"
```

## Use Python

Library mode is intended for trusted applications:

```python
from cmodel import cap, fs, llm

@cap(fs_read=["notes"], llm=True)
def summarize(path: str) -> str:
    return llm.ask(f"Summarize: {fs.read_text(path)}")
```

Runner mode executes a script with explicit capabilities:

```python
from cmodel import cap, fs

@cap(fs_write=["out"])
def main() -> None:
    fs.write_text("out/report.txt", "ok")

if __name__ == "__main__":
    main()
```

```sh
cml run examples/system_report.py
```

See [Python scripting](docs/python-scripting.md) and the
[security model](docs/security.md) for capability and enforcement rules.

## Schedule and extend

- Schedule a Python script with `cml schedule add FILE.py --every 1m`.
- Inspect stored runs with `cml tasks list` and `cml tasks show RUN_ID`.
- Enable experimental integrations only through `[experiments]` in the config file.
- The loopback API is experimental and has placeholder endpoints; see [API](docs/api.md).

## Configuration

`cml config path` prints the active TOML path. `cml config show` prints the defaults.
`CMODEL_*` variables override `CML_*` variables, which override TOML values. See
[Configuration](docs/config.md).

## Development

```sh
uv sync --locked --all-groups
uv run pytest -q
uv run ruff check .
uv run mypy --strict
uv audit --locked
actionlint .github/workflows/*.yml
./scripts/build.sh
```

See [Development](docs/development.md) for the test layout, build process,
performance gates, and contribution guidelines.

## License

Released under the [MIT License](LICENSE) by [Carlos Lurqui](https://github.com/carloslurquim).

---

<div align="center">
  <img src="https://github.com/user-attachments/assets/0945efd1-4df0-4257-a7b5-5fabc3468894">
</div>
