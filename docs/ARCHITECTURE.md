# C-Model architecture

Status: M1 added the LLM layer and fast CLI commands. Sandbox, DSL, tasks,
TUI, browser, and API remain deferred.

## Process model

```text
CLI / TUI process
  argparse fast path
  RuntimeContext(config, paths)
    |
    +-- command module (lazy import)
          +-- ask/chat: LlmClient -> ollama.AsyncClient -> Ollama HTTP
          +-- models/pull: LlmClient -> registry and pull progress
          +-- doctor: stdlib /api/version and /api/tags probes
          +-- future: supervisor, scheduler, sandbox, TUI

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

M1 does not spawn workers. M2 adds Hello, Caps, Call, Result, Log, Progress,
Cancel, Done, and Error messages. Every message will carry `id`, `type`, and
`ts`, with newline-delimited JSON over a Pipe.

## LLM layer

```text
ask/chat command
  loader: config defaults + CLI flags
  LlmClient.__init__: ensure_no_proxy(), import ollama
  require_model -> /api/tags
  chat_stream -> /api/chat (NDJSON)
    raw chunk -> StreamMetrics.observe -> coalesce(33 ms) -> stdout
  pull_model -> /api/pull -> PullProgress -> bounded progress bar

cancellation:
  SIGINT -> asyncio.run cancel -> stream aclose -> exit 130
```

M0 command flow remains valid for the fast path. M1 adds the ask sequence:

```text
argv -> parser -> dispatch -> RuntimeContext -> ask.run
     -> LlmClient.require_model -> LlmClient.chat_stream
     -> metrics + plain output
```

Pull sequence:

```text
argv -> parser -> dispatch -> pull.run -> LlmClient.pull_model
     -> PullProgress events -> throttled progress output
```

## Sequences

M0 command flow:

```text
argv -> __main__ -> parser -> dispatch -> RuntimeContext -> command.run
```

M1 (ask), M2 (run), and M6 (pull, schedule) sequences are deferred to their
milestones.
