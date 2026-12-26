<div align="center">

<img src="docs/banner.png" alt="C-Model banner">

# C-Model

Linux CLI and `cmodel` library for local AI, sandboxed Python, and scheduled automation.

[![CI](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml/badge.svg)](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/cmodel-kit?color=2563EB)](https://pypi.org/project/cmodel-kit/)
[![Release](https://img.shields.io/github/v/release/carloslurquim/c-model?color=2563EB)](https://github.com/carloslurquim/c-model/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-2563EB)](LICENSE)

</div>

C-Model runs local Ollama models from the `cml` command-line interface or the
`cmodel` Python library. It also provides a sandbox runner for Python scripts,
scheduling, configuration, and diagnostics. Library mode is for trusted code;
runner mode applies kernel restrictions to untrusted scripts.

## Install

Download the Linux CLI from [GitHub Releases](https://github.com/carloslurquim/c-model/releases/latest):

```sh
unzip cml-linux-x86_64-<version>.zip
cd cml
./cml --version
```

Install the library and `cml` CLI from PyPI:

```sh
pip install cmodel-kit
```

The import remains `cmodel` and the command remains `cml`. For source work,
install Python 3.14 and [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run cml --version
```

To install from this checkout, run `uv pip install .`.

## Quick start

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

## CLI

`cml --help` lists commands. `cml version` prints the installed version and, in
source checkouts, the Git SHA. `cml version --check-github` checks the latest
GitHub release; only that flag uses the network. See the [CLI reference](docs/cli.md).

`cml config path` prints the active TOML file and `cml config show` prints the
defaults. See [Configuration](docs/config.md).

## Python library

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

Library mode is not a sandbox. `@cap` opts trusted calls into capability checks;
it does not isolate Python code. See [Python scripting](docs/python-scripting.md).

## Runner and isolation

`cml run` executes a Python file in a spawned child with a static capability
manifest, rlimits, audit records, and active Landlock enforcement. Missing
enforcement fails closed. Stdlib and private `cmodel` imports are not a security
boundary. See the [security model](docs/security.md).

## Scheduling

Schedule a script with `cml schedule add FILE.py --every 1m`. Inspect stored
runs with `cml tasks list` and `cml tasks show RUN_ID`. See the
[scheduler guide](docs/scheduler.md).

## API

The loopback API is experimental, off by default, and has placeholder endpoints.
See the [API guide](docs/api.md).

## Development

```sh
uv sync --locked --all-groups
uv run pytest -q
uv run ruff check .
uv run mypy --strict
uv audit --locked
uv build --wheel
actionlint .github/workflows/*.yml
./scripts/build.sh
```

See [Development](docs/development.md) for the test layout, build process,
performance gates, and contribution guidelines.

## License

Released under the [MIT License](LICENSE) by [Carlos Lurqui](https://github.com/carloslurquim).


<!-- <div align="center">
  <img src="https://github.com/user-attachments/assets/cc62abce-47e4-4137-9519-32c87159cf61">
</div> -->