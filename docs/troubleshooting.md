# Troubleshooting

- `cml doctor` reports Ollama reachability and sandbox status.
- `cml pull qwen3:1.7b` installs the default model when it is missing.
- Degraded Landlock leaves interpreter checks and rlimits active. Check `cml doctor`.
- Strict mode with degraded Landlock fails with CM-E702 by design.
- Browser commands are experimental. Set `[experiments] browser = true`.
- `jobs.spawn` is experimental and sequential. Set `[experiments] jobs = true`.
- `cml serve` is experimental. Set `[experiments] api = true` and `[api] enabled = true`.
- Reduce `core.num_ctx` when the first token is slow.
- `cml --plain` disables color and terminal control sequences.
- `.cm` scripts and the CM repl are archived in `.internal/experimental/cm/`;
  migrate scripts to Python and `cmodel` as described in [Python scripting](python-scripting.md).
