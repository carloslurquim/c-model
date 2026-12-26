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

`ask`, `chat`, `models`, `model`, `rm`, `ps`, `pull`, and `bench` use the
Ollama client. `ask` streams by default; `--no-stream` prints one answer and
metrics. `pull` prints bounded progress.

## Script commands

`run` executes a `.cm` file in a spawned child. `repl` opens a CM prompt.
`sandbox` runs an arbitrary command under policy. `experiments` manages flags.

## Task commands

`schedule`, `tasks`, `daemon`, and `service` manage stored schedules, runs,
and the user service unit.

## System commands

`status` prints CPU, RAM, and disk percentages. `doctor` prints host and
model diagnostics. `temp` prints CPU temperature. `install` copies the bundle
to user paths.

Run `cml COMMAND --help` for exact arguments.
