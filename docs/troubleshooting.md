# Troubleshooting

Run `cml doctor` first. It reports Ollama reachability, Landlock status, and
basic host diagnostics.

## Setup

- `cml pull qwen3:1.7b` installs the default model when it is missing.
- Browser commands are experimental. Set `[experiments] browser = true`.
- `jobs.spawn` is experimental, sequential, requires `exec`, and is blocked in
  runner mode. Set `[experiments] jobs = true` for library use.
- `cml serve` is experimental. Set `[experiments] api = true` and
  `[api] enabled = true`; see [API](api.md) for its placeholder endpoints.
- Reduce `core.num_ctx` when the first token is slow.
- `cml --plain` disables color and terminal control sequences.

## Sandbox and scripts

- Degraded, disabled, or unavailable Landlock prevents `cml run` and scheduled
  Python execution with CM-E702.
- Strict mode with degraded Landlock fails with CM-E702 by design.
- `CM-E706` means a guarded call ran without `@cap`; `CM-E707` means an import
  outside the allowed stdlib and `cmodel` set was attempted.
- `.cm` scripts and the CM repl were archived during development in
  `.internal/experimental/cm/`; that ignored archive is not included in public
  clones or release bundles. Migrate scripts to Python and `cmodel` as
  described in [Python scripting](python-scripting.md).

See [Security](security.md) for the full enforcement matrix.
