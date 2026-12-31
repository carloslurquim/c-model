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

## Output conventions

`cml` uses a restrained blue palette: blue for identity and headings, green for
success, yellow for warnings and degraded states, red for errors, and muted
text for secondary information. Symbols accompany status messages so meaning
never depends on color alone. Success uses `✓`; warnings use `!`. Without
UTF-8, or with `CML_ASCII=1`, these become `ok:` and `warning:`.

Colors are disabled automatically when output is piped or redirected, and by
`NO_COLOR`, `TERM=dumb`, `--no-color`, or `--plain`. Tables stay aligned in
plain output; key-value output uses padded labels. Long terminal output is
wrapped by Rich on a TTY and remains readable in narrow terminals.

stdout carries primary results, requested content, and JSON. stderr carries
warnings, errors, metrics, diagnostics, spinners, and progress. `--quiet`
suppresses nonessential messages but never hides errors. `--verbose` adds
sandbox diagnostics where available; `--debug` enables debug logging and
tracebacks for unexpected errors.

A bare `cml` prints a compact wordmark, the installed version, a short command
list, and a help hint. It never collects system metrics, calls Ollama, or
makes network requests. `cml --json` returns one JSON document instead.

Spinners appear only on a TTY, start after about 200 ms, and go to stderr. They
are disabled for fast operations, non-interactive output, reduced motion,
`--plain`, `--json`, and token streaming. Progress bars use only real
completed and total values; unknown totals never display invented percentages.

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
`version` prints the installed and package versions;
`version --check-github` checks the latest release using the network.

JSON requests are accepted before or after a command. Commands with `--json`
write one envelope to stdout: `{"ok", "command", "data", "error", "metrics"}`.
`config path --json` returns `data.path`; `config show --json` returns
`data.toml`; `config edit --json` is unsupported and returns `CML-CFG-005`.
Errors use stable codes and never include ANSI styling, banners, progress, or
diagnostic text on stdout. `cml --json` returns the same envelope for the bare
invocation.

## Model commands

`ask`, `chat`, `models`, `model`, `rm`, `ps`, and `pull` use the Ollama client.
`ask` streams by default; `--no-stream` prints one answer and metrics. `pull`
prints its summary to stderr when it finishes. `ask` and `chat` never show a
spinner while tokens are streaming; latency metrics are written to stderr.

```sh
cml ask "Explain Landlock briefly" --no-stream
cml pull qwen3:1.7b
cml models
```

## Script and task commands

`run` executes a `.py` file top-to-bottom in a spawned sandbox child. A `.cm`
path or the `repl` compatibility command fails with `CM-E708` and points to the
archived legacy runtime. `sandbox` runs an arbitrary command under a capability
policy. It accepts `--timeout SECONDS`, `--env NAME`, `--read`, `--write`,
`--net`, and `--exec`; timeout exits 5 after terminating the child process
group. `experiments` manages flags, and `experiments show` prints effective
values.

```sh
cml run examples/system_report.py
cml sandbox -- ls
```

`schedule list` and `tasks definitions` show task definitions; `tasks list`
shows execution runs. Unknown task or run identifiers exit 4 with CM-E501.
`schedule`, `tasks`, and `daemon` manage stored schedules and runs. The
experimental `service` command manages the user service unit when
`[experiments] jobs = true`. See [Scheduler](scheduler.md).

## Experimental commands

`browser` and `serve` are off by default. Without their experiment flags they
exit with code 3 and `CML-E010`. Browser and API surfaces are intentionally
limited; see [API](api.md) before using `serve`.

`repl` is archived and `service` is gated; both appear in global help with
explicit labels. `temp` prints CPU temperature. Run `cml COMMAND --help` for
exact arguments.
