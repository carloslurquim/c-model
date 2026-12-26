# Troubleshooting

- `cml doctor` reports Ollama reachability and sandbox status.
- `cml pull qwen3:1.7b` installs the default model when it is missing.
- Degraded Landlock prevents Python runner execution with CM-E702. Check `cml doctor`.
- Strict mode with degraded Landlock fails with CM-E702 by design.
- Browser commands are experimental. Set `[experiments] browser = true`.
- `jobs.spawn` is experimental and sequential. Set `[experiments] jobs = true`.
- `cml serve` is experimental. Set `[experiments] api = true` and `[api] enabled = true`.
- Reduce `core.num_ctx` when the first token is slow.
- `cml --plain` disables color and terminal control sequences.
- `.cm` scripts and the CM repl were archived during development in
  `.internal/experimental/cm/`; that ignored archive is not included in public
  clones or release bundles. Migrate scripts to Python and `cmodel` as
  described in [Python scripting](python-scripting.md).
