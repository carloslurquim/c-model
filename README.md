 <div align="left">

<img src="./docs/banner.png">

`cml` is a Linux CLI for local AI, CM scripting, and scheduled automation.

[Installation](#installation) | [Quickstart](#quickstart) | [Documentation](#documentation)

</div>

<p align="left">
  <a href="https://github.com/carloslurquim/c-model/actions/workflows/ci.yml"><img src="https://github.com/carloslurquim/c-model/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/carloslurquim/c-model/releases/latest"><img src="https://img.shields.io/github/v/release/carloslurquim/c-model" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
</p>

---

## Installation

Download the latest Linux release from [GitHub Releases](https://github.com/carloslurquim/c-model/releases/latest):

```sh
unzip cml-linux-x86_64-0.2.2.zip
cd cml
./cml --version
```

PyPI publication is planned; until then use the zip from GitHub Releases.

## Quickstart

C-Model provides a set of commands that work without Ollama or external services:

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
```

Run a CM script or interact with a local model:

```sh
cml run examples/system_report.cm
cml ask "Explain Landlock briefly"
```

Start the interactive CLI:

```sh
cml
```

## Features

<details>
<summary>
<!--  <img src="https://api.iconify.design/iconoir/cpu.svg?color=%233776AB" width="16" height="16" align="absmiddle" />-->
  <sub>MODELS & INFERENCE</sub>
</summary>

- <sub>**Ollama client**: Native streaming client for local model inference.</sub>
- <sub>**Model registry**: Model discovery, metadata and registry management.</sub>
- <sub>**Pull progress**: Real-time model download progress and status tracking.</sub>

</details>

<details>
<summary>
<!--  <img src="https://api.iconify.design/iconoir/terminal.svg?color=%233776AB" width="16" height="16" align="absmiddle" />-->
  <sub>EXECUTION & SECURITY</sub>
</summary>

- <sub>**Sandboxed execution**: Isolated execution environment for `.cm` scripts.</sub>
- <sub>**Capabilities**: Explicit permission-based access to system resources.</sub>
- <sub>**Resource limits**: Controlled execution budgets and resource consumption.</sub>
- <sub>**Audit logs**: Execution records and security event tracking.</sub>

</details>

<details>
<summary>
<!--  <img src="https://api.iconify.design/iconoir/calendar.svg?color=%233776AB" width="16" height="16" align="absmiddle" />-->
  <sub>TASKS & AUTOMATION</sub>
</summary>

- <sub>**SQLite storage**: Persistent, database-backed scheduling.</sub>
- <sub>**Overlap prevention**: Prevents conflicting or overlapping executions.</sub>
- <sub>**Foreground daemon**: Scheduler daemon with foreground operation.</sub>

</details>

<details>
<summary>
<!--  <img src="https://api.iconify.design/iconoir/server.svg?color=%233776AB" width="16" height="16" align="absmiddle" />-->
  <sub>HTTP & AUTHENTICATION</sub>
</summary>

- <sub>**Loopback HTTP**: Local-only HTTP API endpoint.</sub>
- <sub>**Bearer authentication**: Token-based authentication for API access.</sub>

</details>

## Examples

```sh
cml --version                         # print version
cml status                            # show system resources
cml doctor                            # inspect host and model status
cml config path                       # print configuration path
cml config show                       # display default configuration
cml run examples/system_report.cm     # execute a CM script
cml ask "Explain Landlock briefly"    # query the default model
cml                                   # open the interactive CLI
```

## Performance

Historical measurements use a synthetic reference label and never publish host details. See [Performance](docs/performance.md) for budgets, estimator examples, and build metrics.

<p align="center">
  <img src="docs/perf/charts/startup.svg" alt="Startup performance" width="100%">
</p>

<p align="center">
  <img src="docs/perf/charts/bundle.svg" alt="Bundle composition" width="100%">
</p>

<p align="center">
  <img src="docs/perf/charts/gates.svg" alt="Validation gates" width="100%">
</p>

Raw measurements: [`docs/perf/data.json`](docs/perf/data.json).

## Documentation

- [CLI Reference](docs/cli.md)
- [Configuration](docs/config.md)
- [CM Language](docs/language.md)
- [Security](docs/security.md)
- [Scheduler](docs/scheduler.md)
- [Getting Started](docs/getting-started.md)
- [Development](docs/development.md)
- [Performance](docs/performance.md)
- [Troubleshooting](docs/troubleshooting.md)

## License

Released under the [MIT License](LICENSE), built by [Carlos Lurqui](https://github.com/carloslurquim).

