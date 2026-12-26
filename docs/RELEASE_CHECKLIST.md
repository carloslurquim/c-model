# Release checklist

Current version: 0.2.0.

- [x] v0.2.0 tagged and release published
- [x] Downloaded asset passes six scrubbed commands
- [x] Downloaded asset `cml` no args does not launch TUI
- [x] Downloaded asset `cml browser` exits 3 with `CML-E010`
- [ ] Fresh idle perf gate after host load clears; confirm all gates pass with median <= budget * 1.20. Blocked-by-host: guard requires load1 <= 0.25 * cores.
- [ ] `cml pull <small model>` shows determinate progress bar against a real Ollama server and prints a summary line. Not run against a real model in this maintenance pass.
- [ ] `cml run <script>` with SIGINT exits 130, kills the child and its descendants, leaves no orphan. Blocked-by-host: `sys.exec` returns Errno 11 here; deterministic coverage only.
