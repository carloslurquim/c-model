# C-Model (cml)

C-Model is a Linux CLI and TUI for local AI, sandboxed CM scripts, and scheduled automation.

Requires Linux x86_64, glibc 2.39 or newer, and Python 3.14 for source installs.

Install from source:

```sh
uv sync
uv run cml --version
```

## What it is

- A command-line client for Ollama models, streaming chat, and pull progress.
- A typed automation runtime with deny-by-default capabilities.
- A local task scheduler with SQLite storage and a Textual terminal UI.

## What it is not

- A model downloader or a bundled browser.
- A cloud service.
- A general-purpose Python plugin host.

## Install

From a release zip: unzip the release asset, then run `./cml/cml install` from
the extracted directory. The zip contains a self-contained Linux bundle.

From source:

```sh
uv sync
uv run cml --help
```

## Quickstart

The six commands below form the guaranteed baseline. They need no Ollama,
scheduler, TUI, API, or browser.

```sh
uv run cml --version
uv run cml --help
uv run cml status
uv run cml doctor
uv run cml config path
uv run cml config show
```

Optional commands need their own services or flags:

```sh
uv run cml ask "Explain Landlock in one paragraph"
uv run cml run examples/system_report.cm
uv run cml
```

`cml ask` needs a running Ollama server. `cml` with no command starts the TUI
only on a terminal.

## Command reference

| Command | Purpose |
| --- | --- |
| `ask` | Ask a model one question. |
| `chat` | Start an interactive chat. |
| `run` | Run a CM script in a sandbox. |
| `repl` | Start the CM prompt. |
| `tasks` | Inspect or control runs. |
| `schedule` | Manage stored schedules. |
| `daemon` | Run the scheduler in the foreground. |
| `service` | Install or remove the user service unit. |
| `models` | List installed models. |
| `model` | Inspect or copy a model. |
| `rm` | Delete a model. |
| `ps` | List loaded models. |
| `pull` | Download a model with progress. |
| `browser` | Detect browsers or use CDP tools. |
| `sandbox` | Run a command under policy. |
| `experiments` | Show or set experiment flags. |
| `serve` | Run the loopback API. |
| `doctor` | Show environment diagnostics. |
| `bench` | Measure model latency. |
| `install` | Copy the bundle to user paths. |
| `config` | Print, show, or edit configuration. |
| `status` | Show CPU, RAM, and disk metrics. |
| `temp` | Show CPU temperature. |

Run `cml <command> --help` for the exact arguments of a command.

## CM language

```text
@cap(fs_write=["./out"])
flow main {
  fs.write_text("./out/report.txt", "ok")
}
```

Run a script with `cml run script.cm`. Capabilities are checked before I/O and
again at runtime. See `docs/CM_LANGUAGE.md` for types, builtins, error codes,
and limits.

## Configuration

```toml
[core]
model = "qwen3:1.7b"
timeout_s = 120

[ollama]
host = "http://127.0.0.1:11434"
```

See `docs/config.md` for the full file, paths, environment variables, and
precedence.

## Performance

The perf gate measures source startup, model overhead, spawn, parsing, TUI
startup, and bundle size. It applies a 20 percent budget slack. The reference
host runs Linux 7.2.15+kali-amd64 on 8 cores with 16 GB RAM. Measurements use
an idle host with load1 below 0.5 multiplied by the core count. Raw values are
in `docs/perf/data.json`.

The bundle keeps a small launcher for the fastest commands. Other commands
start the bundled interpreter. The charts below show measured values against
slack limits, bundle composition, and individual gate results.

![Startup](docs/perf/charts/startup.svg)

![Bundle composition](docs/perf/charts/bundle.svg)

![Gates](docs/perf/charts/gates.svg)

## Development

```sh
uv sync
uv run pytest -q
uv run ruff check .
uv run mypy --strict
./scripts/build.sh
```

See `docs/ARCHITECTURE.md` for the process model and command sequences. See
`docs/SECURITY.md` for enforcement details.

## Troubleshooting

- `cml doctor` reports Ollama reachability and sandbox status.
- `cml pull qwen3:1.7b` installs the default model when it is missing.
- Degraded Landlock leaves interpreter checks and rlimits active.
- Browser commands need Chrome or Chromium installed outside cml.
- Reduce `core.num_ctx` when the first token is slow.
- `cml --plain` disables color and terminal control sequences.

## Changelog policy

Every user-visible change gets an entry in Unreleased in `CHANGELOG.md` before
the next version is tagged.

## License and credits

MIT License. See `LICENSE`.

Built by Carlos Lurqui &mdash; https://github.com/carloslurquim. MIT License.
