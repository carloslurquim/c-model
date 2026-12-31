# C-Model

Linux CLI and `cmodel` Python library for local Ollama AI, kernel-restricted
script execution, and scheduled automation.

[![CI](https://img.shields.io/github/actions/workflow/status/carloslurquim/c-model/ci.yml?branch=main)](https://github.com/carloslurquim/c-model/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/carloslurquim/c-model)](https://github.com/carloslurquim/c-model/releases)
[![PyPI](https://img.shields.io/pypi/v/cmodel-kit)](https://pypi.org/project/cmodel-kit/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Contents

[Quick start](#quick-start) · [Python library](#python-library) ·
[Scheduling](#scheduling) · [CLI commands](#cli-commands) ·
[Architecture and file layout](#architecture-and-file-layout) ·
[Data and formats](#data-and-formats) · [Quality assurance](#quality-assurance) ·
[Contact and support](#contact-and-support) · [Status and limitations](#status-and-limitations) ·
[License](#license) · [Contributing](#contributing) · [FAQ](#faq)

C-Model is for Linux developers who want local model commands, auditable Python
script runs, and a scheduler without a hosted service. Use `cml` for commands and
`cmodel` for trusted application code. `cml run` adds Landlock, seccomp,
rlimits, a static capability manifest, and audit records for untrusted scripts.

📂 **scripts and prompts** → ⚙️ **C-Model capabilities and Linux sandbox** → ✅ **local AI results, audited runs, scheduled tasks**

- 🎯 **Local AI workflows** — use Ollama through `cml ask`, `cml chat`, and the
  `cmodel.llm` API.
- 🛡️ **Explicit capabilities** — declare filesystem, network, model, and exec
  access with `@cap`; nested scopes narrow at call time.
- 🧪 **Kernel-backed runs** — `cml run` fails closed when active Landlock
  enforcement is unavailable.
- ⏱️ **Durable scheduling** — SQLite stores task definitions, runs, and events;
  `cml daemon` executes due tasks.
- 🩺 **Actionable diagnostics** — `cml status`, `cml doctor`, and `cml beta inspect`
  expose the effective environment.

## Quick start

Requires Linux x86_64 for the bundled CLI, or Linux with Python 3.12+ and `uv`
for source installs. Ollama is needed only for model commands.

```sh
curl -fsSL https://github.com/carloslurquim/c-model/releases/latest/download/install.sh | sh
```

Alternatively, install the Python package and CLI:

```sh
pip install cmodel-kit
```

From a source checkout:

```sh
uv sync
uv run cml --version
```

These checks work without Ollama:

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
```

With Ollama running:

```sh
cml ask "Explain Landlock briefly"
cml run examples/system_report.py
```

## Python library

Library mode is for trusted code. `@cap` opts calls into capability checks; it
does not isolate Python code.

```python
from cmodel import cap, fs, llm


@cap(fs_read=["notes"], llm=True)
def summarize(path: str) -> str:
    return llm.ask(f"Summarize: {fs.read_text(path)}")
```

Runner mode uses static declarations before the child process starts:

```python
from cmodel import cap, fs


@cap(fs_write=["out"])
def main() -> None:
    fs.write_text("out/report.txt", "ok")


if __name__ == "__main__":
    main()
```

Save that file as `report.py`, then run:

```sh
cml run report.py
```

See [Python scripting](docs/python-scripting.md) for the public API and
[Security model](docs/security.md) for trust boundaries.

## Scheduling

```sh
cml schedule add report.py --every 1m
cml schedule list
cml tasks list
cml tasks show RUN_ID
cml daemon
```

Schedules use `every("1m")` or five-field `cron(...)` expressions. Intervals
shorter than 60 seconds are rejected. See [Scheduler](docs/scheduler.md).

## CLI commands

| Command | Use |
| --- | --- |
| `cml ask`, `cml chat` | Ask or chat with a local Ollama model |
| `cml run` | Execute a Python file under capability and kernel restrictions |
| `cml schedule`, `cml tasks`, `cml daemon` | Register, inspect, and run scheduled scripts |
| `cml models`, `cml pull`, `cml rm`, `cml ps` | Manage local models |
| `cml sandbox` | Run an argv command under a declared policy |
| `cml config`, `cml status`, `cml doctor` | Configure and diagnose the runtime |
| `cml serve` | Experimental loopback HTTP API, off by default |

See [CLI reference](docs/cli.md) and [Configuration](docs/config.md).

## Architecture and file layout

| Path | Role |
| --- | --- |
| `src/cmodel/cli/` | `argparse` command surface and lazy command dispatch |
| `src/cmodel/_sandbox/` | Landlock, seccomp, rlimits, and capability policy |
| `src/cmodel/runtime/` | Child protocol, executor, supervisor, scheduler, and SQLite store |
| `src/cmodel/api/` | Experimental loopback API and bearer-token handling |
| `src/cmodel/` | Public API modules: `fs`, `llm`, `net`, `sys`, `store`, `config`, `jobs` |
| `scripts/` | Build, release, smoke, and performance helpers |
| `tests/core/`, `tests/distribution/`, `tests/experimental/` | Unit, packaging, and opt-in feature tests |
| `docs/` | Task-oriented guides, reference pages, and troubleshooting |
| `examples/` | Runnable Python examples |

Naming follows the installed surface: the distribution is `cmodel-kit`, the
import is `cmodel`, and the command is `cml`. Configuration keys use lowercase
`section.key`; environment overrides use `CML_SECTION_KEY` or the higher-priority
`CMODEL_SECTION_KEY`. Source files are lowercase with underscores, tests use
`test_*.py` or domain filenames, and documentation uses lowercase hyphens.

## Data and formats

| Data | Format | Location |
| --- | --- | --- |
| Configuration | TOML | File printed by `cml config path` |
| Task definitions, runs, and events | SQLite with WAL | Configured `paths.state` |
| CLI results and errors | JSON envelopes with `--json` | stdout and stderr |
| Streaming API responses | Server-sent events | Experimental API only |
| Build and diagnostic reports | Text, JSON, and generated SVG | `dist/` during local builds |

No user data is collected by the CLI. `cml version --check-github` is the only
documented command that contacts GitHub, and network access otherwise requires
an explicit capability.

## Quality assurance

```sh
uv sync --locked --all-groups
uv run ruff check .
uv run mypy --strict
uv run pytest -q
uv build --wheel
actionlint .github/workflows/*.yml
shellcheck scripts/*.sh install.sh
./scripts/build.sh
```

CI also runs `uv audit --locked`, the release consistency check, kernel
isolation tests, performance gates, bundle tests, and a scrubbed-minimal
CLI loop. See [Development](docs/development.md) and
[Documentation index](docs/README.md).

## Contact and support

- Questions and ideas: [GitHub Discussions](https://github.com/carloslurquim/c-model/discussions)
- Bugs and features: [issue forms](https://github.com/carloslurquim/c-model/issues/new/choose)
- Vulnerabilities: [SECURITY.md](SECURITY.md); never open a public security issue
- Maintainer: [Carlos Lurqui](https://github.com/carloslurquim)

## Status and limitations

C-Model is Beta and Linux-only. Stdlib and private `cmodel` imports are not a
security boundary by themselves. The loopback API is experimental, disabled by
default, and its model/task endpoints are placeholders. Library mode is not a
sandbox. See [Troubleshooting](docs/troubleshooting.md) and
[Experimental features](docs/experimental/README.md).

## License

Released under the [MIT License](LICENSE) by
[Carlos Lurqui](https://github.com/carloslurquim).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## FAQ

### Does the library sandbox trusted code?

No. `cmodel` capability checks control guarded calls in trusted code. Use
`cml run` when the script itself is untrusted.

### Which platforms are supported?

Linux only. The bundled CLI is Linux x86_64; source installs require Python
3.12 or newer and rely on Linux isolation primitives.

### What if Landlock is unavailable?

Runner mode fails closed with CM-E702. `cml doctor` reports the kernel and
sandbox state.

### Why is the API placeholder?

The loopback API is opt-in and experimental. Its model and task routes do not
return real data; use `cml` or the Python library instead.
