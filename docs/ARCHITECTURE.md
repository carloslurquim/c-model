# C-Model architecture

Status: M0 skeleton. This document grows with each milestone.

## Process model

```text
CLI / TUI process
  argparse fast path
  RuntimeContext(config, paths)
    |
    +-- command module (lazy import)
          |
          +-- future: LLM client, supervisor, scheduler

Future script execution:
  parent --JSON lines over Pipe--> spawned child --Landlock/rlimits--> interpreter
```

## Module map

```text
src/cml/
  __main__.py     fast dispatch, --version before argparse
  cli/parser.py   argparse only
  cli/dispatch.py lazy command imports
  app.py          RuntimeContext composition
  config.py       defaults < TOML < CML_* environment
  errors.py       typed errors and exit codes
  logging.py      rotating JSON log, TTY-only stderr formatter
  paths.py        XDG paths and configured overrides
```

## IPC protocol

M0 does not spawn workers. M2 adds Hello, Caps, Call, Result, Log, Progress,
Cancel, Done, and Error messages. Every message will carry `id`, `type`, and
`ts`, with newline-delimited JSON over a Pipe.

## Sequences

M0 command flow:

```text
argv -> __main__ -> parser -> dispatch -> RuntimeContext -> command.run
```

M1 (ask), M2 (run), and M6 (pull, schedule) sequences are deferred to their
milestones.
