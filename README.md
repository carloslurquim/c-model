<div align="center">

<img src="docs/banner.png" alt="C-Model banner">

# C-Model

Linux CLI and `cmodel` library for local AI, Python sandboxing, and scheduled automation.

[![CI](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml/badge.svg)](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/carloslurquim/c-model?color=2563EB)](https://github.com/carloslurquim/c-model/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-2563EB)](LICENSE)
[![Documentation](https://img.shields.io/badge/docs-site-2563EB)](https://carloslurquim.github.io/c-model/)

[Installation](#installation) · [Quickstart](#quickstart) · [Documentation](#documentation) · [Performance](#performance)

</div>

## Overview

C-Model provides the `cml` command-line interface for local Ollama models,
sandboxed Python scripts, and SQLite-backed scheduled tasks. Browser, API, jobs,
and TUI integrations are experimental and are not part of the default workflow.

## Installation

Download the Linux CLI from [GitHub Releases](https://github.com/carloslurquim/c-model/releases/latest):

```sh
unzip cml-linux-x86_64-0.3.0.zip
cd cml
./cml --version
```

The package is not published to PyPI. For development from a source checkout,
install Python 3.14 and [uv](https://docs.astral.sh/uv/), then run `uv sync`.
Install the importable library from this checkout with `uv pip install .`.

## Quickstart

These commands do not require Ollama:

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
```

Run a sandboxed script or query the default local model:

```sh
cml run examples/system_report.py
cml ask "Explain Landlock briefly"
```

## Performance

<p align="center">
  <img src="docs/perf/charts/build-metrics.svg" alt="Build metrics" width="100%">
</p>

Build metrics use a synthetic Linux reference profile and exclude host details.
See [performance budgets and estimates](docs/performance.md) or the
[historical raw data](docs/perf/data.json).

## Documentation

| Guide | Contents |
| --- | --- |
| [Getting started](docs/getting-started.md) | Installation and first commands |
| [CLI](docs/cli.md) | Commands and global options |
| [Configuration](docs/config.md) | Defaults, TOML, and environment variables |
| [Python scripting](docs/python-scripting.md) | Library API, runner, and capabilities |
| [Security](docs/security.md) | Sandbox enforcement and error taxonomy |
| [Scheduler](docs/scheduler.md) | Scheduled tasks and run storage |
| [Troubleshooting](docs/troubleshooting.md) | Common setup and runtime issues |
| [Development](docs/development.md) | Tests, builds, metrics, and documentation |

## Security

- Capabilities deny filesystem, network, LLM, exec, environment, and browser access by default.
- Scripts run in spawned children with resource limits and audit records.
- Python runner execution fails closed when active Landlock enforcement is unavailable; trusted library mode is unsandboxed.

See the [security model](docs/security.md) for enforcement states and error codes.

## Development

```sh
uv sync
uv run pytest -q
uv run ruff check .
uv run mypy --strict
./scripts/build.sh
```

See [development documentation](docs/development.md) for bundle, site, and metrics commands.

## License

Released under the [MIT License](LICENSE) by [Carlos Lurqui](https://github.com/carloslurquim).
