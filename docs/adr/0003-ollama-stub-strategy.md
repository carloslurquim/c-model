# ADR 0003: Ollama stub strategy

Status: accepted for M1.

## Decision

Tests use a stdlib asyncio HTTP stub under `src/cml/llm/stub/`. No shipped
command imports it. The stub implements `/api/version`, `/api/tags`,
`/api/show`, `/api/chat`, `/api/generate`, and `/api/pull`, with configurable
delays, progress totals, capabilities, and bad-JSON responses.

## Reason

A real model is unnecessary for protocol, streaming, retry, and cancellation
tests. A local stub keeps the suite deterministic and avoids hidden network
traffic.

## Consequences

The stub must stay compatible with the pinned Ollama SDK. M6 packaging must
not collect this test fixture in the bundle.
