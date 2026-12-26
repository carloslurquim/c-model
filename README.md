<div align="center">

```
  ██████     ███    ███  ██████  ██████  ███████ ██
 ██          ████  ████ ██    ██ ██   ██ ██      ██
 ██          ██ ████ ██ ██    ██ ██   ██ █████   ██
 ██          ██  ██  ██ ██    ██ ██   ██ ██      ██
  ██████     ██      ██  ██████  ██████  ███████ ███████
```

C-Model (`cml`) is a Linux CLI and TUI for local AI, CM scripts, and scheduled automation.

Install: `uv add c-model` or use the release zip.

Run: `cml --version`

</div>

[![CI](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml/badge.svg)](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/carloslurquim/c-model)](https://github.com/carloslurquim/c-model/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Examples

```sh
cml --version                         # print version
cml status                            # show CPU, RAM, disk
cml doctor                            # show host and model status
cml config path                       # print config path
cml config show                       # print default config
cml run examples/system_report.cm     # run a sandboxed script
cml ask "Explain Landlock briefly"    # ask the default model
cml                                   # start the TUI in a terminal
```

## Installation

From a release zip:

```sh
unzip cml-linux-x86_64-0.1.0.zip
./cml/cml install
```

From source:

```sh
uv add c-model
```

## Features

- Streaming Ollama client with model registry and pull progress.
- Sandboxed CM runner with capabilities, rlimits, and audit logs.
- SQLite scheduler with overlap skip and foreground daemon.
- Textual TUI with six screens and command palettes.
- Loopback API with bearer-token authentication.

## Quickstart

The minimal commands work without Ollama, a TUI, an API, or a browser.

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
```

Optional commands need their services or a terminal:

```sh
cml ask "Explain Landlock in one paragraph"
cml run examples/system_report.cm
cml
```

## Performance

Measured with `scripts/perf_gate.py` on an idle host. The reference host runs
Linux 7.2.15+kali-amd64 on 8 cores with 16 GB RAM. Bars compare actual values
with the 20 percent slack limits.

![Startup](docs/perf/charts/startup.svg)

![Bundle composition](docs/perf/charts/bundle.svg)

![Gates](docs/perf/charts/gates.svg)

Raw values: `docs/perf/data.json`.

## Documentation

- [CLI reference](docs/cli.md)
- [Configuration](docs/config.md)
- [CM language](docs/cm.md)
- [Security](docs/security.md)
- [Scheduler](docs/scheduler.md)
- [API](docs/api.md)
- [Development](docs/development.md)
- [Troubleshooting](docs/troubleshooting.md)

## License and credits

MIT License. See `LICENSE`.

Built by Carlos Lurqui &mdash; https://github.com/carloslurquim. MIT License.
