# ADR 0002: dependency policy

Status: accepted for M0.

## Decision

Runtime dependencies are limited to ollama, psutil, rich, textual, and
websockets, as specified. Dev tools and optional integrations stay out of the
runtime and out of the future bundle.

## Reason

The specification fixes the dependency set. The fast path must not import any
of these packages.

## Consequences

M0 uses only the standard library. Later command modules must import their
heavy dependencies inside the command function.
