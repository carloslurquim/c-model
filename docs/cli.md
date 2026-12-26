# CLI

`cml` is the command-line surface of C-Model. `cml --help` lists the user-facing
commands; `cml COMMAND --help` shows command arguments.

## Global options

| Option | Purpose |
| --- | --- |
| `-h`, `--help` | Print help and exit |
| `--version` | Print version and exit |
| `--config PATH` | Use a specific TOML configuration file |
| `--json` | Request stable machine-readable output |
| `--no-color`, `--plain` | Disable terminal styling |
| `--quiet`, `--verbose`, `--debug` | Adjust output and diagnostics |

## Commands without Ollama

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
cml version
```

`status` prints CPU, RAM, and disk percentages. `doctor` reports Ollama
reachability, sandbox capabilities, and diagnostic details. `config path`
prints the active configuration file, and `config show` prints the defaults.
`version` prints the installed version and source Git SHA when available;
`version --check-github` checks the latest release using the network.

## Model commands

`ask`, `chat`, `models`, `model`, `rm`, `ps`, and `pull` use the Ollama client.
`ask` streams by default; `--no-stream` prints one answer and metrics. `pull`
prints a summary line when it finishes.

```sh
cml ask "Explain Landlock briefly" --no-stream
cml pull qwen3:1.7b
cml models
```

## Script and task commands

`run` executes a `.py` file top-to-bottom in a spawned sandbox child. A `.cm`
path or the `repl` compatibility command fails with `CM-E708` and points to the
archived legacy runtime. `sandbox` runs an arbitrary command under a capability
policy. `experiments` manages feature flags.

```sh
cml run examples/system_report.py
cml sandbox -- ls
```

`schedule`, `tasks`, and `daemon` manage stored schedules and runs. The
experimental `service` command manages the user service unit when
`[experiments] jobs = true`. See [Scheduler](scheduler.md).

## Experimental commands

`browser` and `serve` are off by default. Without their experiment flags they
exit with code 3 and `CML-E010`. Browser and API surfaces are intentionally
limited; see [API](api.md) before using `serve`.

`temp` prints CPU temperature. Run `cml COMMAND --help` for exact arguments.
