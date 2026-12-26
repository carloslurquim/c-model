# Troubleshooting

- `cml doctor` reports Ollama reachability and sandbox status.
- `cml pull qwen3:1.7b` installs the default model when it is missing.
- Degraded Landlock leaves interpreter checks and rlimits active. Check `cml doctor`.
- Strict mode with degraded Landlock fails with CM-E702 by design.
- Browser commands need Chrome or Chromium installed outside cml.
- Reduce `core.num_ctx` when the first token is slow.
- `cml --plain` disables color and terminal control sequences.
