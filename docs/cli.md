# CLI

`cml` dispatches commands through `cmodel.cli.parser` and `cmodel.cli.dispatch`.

## Commands

| Command | Purpose |
| --- | --- |
| `ask` | Ask a model one question |
| `chat` | Interactive terminal chat |
| `run` | Run a Python script in a sandbox |
| `tasks` | Task and run management |
| `schedule` | Schedule management |
| `daemon` | Run scheduler and supervisor |
| `models` | List installed models |
| `pull` | Download a model |
| `model` | Model registry operations |
| `rm` | Delete a model |
| `ps` | List loaded models |
| `browser` | Experimental browser detection |
| `sandbox` | Run a command under policy |
| `experiments` | Manage feature flags |
| `serve` | Experimental loopback API |
| `doctor` | Show environment diagnostics |
| `config` | Show or edit configuration |
| `status` | Show system metrics |
| `temp` | Show CPU temperature |

Global options are `-h/--help`, `--version`, `--config PATH`, `--json`,
`--no-color`, `--plain`, `--quiet`, `--verbose`, and `--debug`.

## Minimal commands

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
```

## Model commands

`ask`, `chat`, `models`, `model`, `rm`, `ps`, and `pull` use the Ollama client.
`ask` streams by default; `--no-stream` prints one answer and metrics. `pull`
prints a summary line when it completes.

## Script commands

`run` executes a `.py` file top-to-bottom in a spawned child. CM and its repl
are archived in `.internal/experimental/cm/`; legacy paths fail with CM-E708.
`sandbox` runs an arbitrary command under policy. `experiments` manages flags.

## Task commands

`schedule`, `tasks`, and `daemon` manage stored schedules and runs.
The experimental `service` command manages the user service unit when
`[experiments] jobs = true`.

## System commands

`status` prints CPU, RAM, and disk percentages. `doctor` prints host and
model diagnostics. `temp` prints CPU temperature.

`browser` and `serve` are experimental and off by default. Each exits with
code 3 and prints the flag to set when invoked without the flag.

Run `cml COMMAND --help` for exact arguments.
