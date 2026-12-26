# CLI

`cml` dispatches commands through `cml.cli.parser` and `cml.cli.dispatch`.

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

`run` executes a `.cm` file in a spawned child. `repl` opens a CM prompt.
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
