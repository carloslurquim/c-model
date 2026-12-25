# ADR 0005: M1 deviations

Status: accepted for M1.

## Decision

One implementation deviation: bare `cml --help` prints a static top-level help
text from `cml.__main__` instead of constructing every argparse subparser. The
commands themselves still use argparse. The static path exists because the
argparse build path exceeded the 60 ms budget under load on this machine.

## Reason

Only the LLM client, streaming, ask, chat, model/pull commands, doctor
extension, required tests, perf gate, bundle smoke, and affected docs were
implemented. Tool calling, agent loop, sandbox, DSL, scheduler, store, TUI,
API server, browser, and experiments flags were not started.

## Consequences

M2 begins from a clean boundary with no partially implemented subsystems. The
static help text must stay synchronized with the command parser.
