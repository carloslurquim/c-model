# C-Model architecture

## Process model

The CLI starts in a fast Python path that handles `--version`, `--help`, and
static help before importing argparse. Commands load lazily through
`cml.cli.dispatch`. The TUI loads only when a terminal starts `cml` with no
command. `cml status` and `cml doctor` load telemetry lazily.

CM scripts run in a spawned child. The parent sends JSON lines over a Pipe.
The child applies interpreter capabilities, rlimits, and available kernel
rules before it calls the CM interpreter.

```text
CLI or TUI -> RuntimeContext -> command -> child process -> CM interpreter
                                 |          |
                                 +-- SQLite task store
```

## IPC protocol

Parent and child exchange newline-delimited JSON messages. Each message has
`id`, `type`, and `ts`. Messages include `Hello`, `Caps`, `Call`, `Result`,
`Log`, `Progress`, `Cancel`, `Done`, and `Error`. A parent deadline sends
`Cancel`, then escalates to SIGKILL after 500 ms. Output is size-bounded.

## Command sequences

```text
ask:       argv -> parser -> context -> ask -> LlmClient -> Ollama /api/chat
run:       argv -> parser -> context -> run -> supervisor -> CM interpreter
pull:      argv -> parser -> context -> pull -> LlmClient -> Ollama /api/pull
schedule:  argv -> parser -> context -> tasks -> scheduler -> SQLite store
```

The loopback API, browser backend, and experiment flags stay optional. The
API listens on loopback and requires a bearer token. See `docs/SECURITY.md`
for enforcement details and degradation behavior.
