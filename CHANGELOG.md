# Changelog
All notable changes to C-Model (cml) are documented in this file.
The format is based on Keep a Changelog
(https://keepachangelog.com/en/1.1.0/) and this project adheres
to Semantic Versioning (https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Plan an agent loop behind the agent_loop experiment flag.
- Plan a Python plugin runtime behind the python_plugins experiment flag.
- Plan remote tools behind the remote_tools experiment flag.
- Plan an optional Playwright browser backend that is never bundled in dist.

## [0.1.2] - 2026-12-26

### Fixed

- Bundle `--version` reported `0.1.0` in the v0.1.1 asset because the version constant was not bumped with the release; version is now reported from a single source and the bundle matches the tag.

## [0.1.1] - 2026-12-26

### Fixed

- Bundle TUI failed on start with `textual.widgets._tab_pane`; collect Textual modules in the frozen build.
- CI ran bundle tests before the build step; reorder the workflow.
- Landlock ruleset creation failing with EPERM on CI no longer raises CM-E702 outside strict mode; degraded mode is recorded as such and interpreter capability checks still enforce denials.
- Perf host-load guard tightened from 0.5 to 0.25 x cores.

## [0.1.0] - 2026-12-26

Initial public release.

### Added

- Add a fast CLI path with --version, --help, global options, and lazy commands.
- Add configuration loading from defaults, TOML, environment variables, and CLI flags.
- Add an Ollama client with streaming, model registry, pull progress, tools, and structured output.
- Add ask and chat commands with token coalescing, metrics, cancellation, and JSON output.
- Add a sandbox with interpreter capabilities, rlimits, Landlock, seccomp fallback, and audit records.
- Add a spawn-based supervisor with strict JSON IPC, deadlines, and kill escalation.
- Add the CM language with lexer, parser, typechecker, interpreter, capabilities, error codes, and limits.
- Add CM builtins for system, filesystem, network, LLM, jobs, time, JSON, notify, store, and environment access.
- Add a CM REPL and a sandboxed run command with structured diagnostics.
- Add SQLite task persistence, a scheduler with overlap skip, daemon, tasks, and schedule commands.
- Add a Textual TUI with six screens, command palette, streaming, live tasks, and reduced-motion controls.
- Add a loopback API with bearer-token authentication and SSE ask responses.
- Add experiment flags, browser detection, and a CDP browser backend.
- Add PyInstaller one-directory packaging, a deterministic zip, build and smoke scripts.
- Add a performance gate with budgets, 20 percent slack, and a host-load guard.
- Add README, architecture, security, language, final report, and ADR documentation.

### Changed

- Route status and doctor through shared host telemetry for accurate CPU and RAM values.
- Report Landlock enforcement status from a probe rather than from configured layers.
- Keep the static fast help synchronized with argparse through a regression test.

### Fixed

- Fix CPU status output that reported uptime instead of CPU percent.
- Fix RAM status output that ignored available memory.
- Fix bundled command exit-code propagation with SystemExit.
- Fix frozen bundle child execution through the --cml-child IPC path.
- Fix notify-send failures falling back to stderr.
- Fix bundle status telemetry and remove stray output in clean environments.
- Fix bundle config path and config show in scrubbed environments.

### Security

- Deny all capabilities by default and canonicalize paths before filesystem access.
- Reject network access without an explicit capability before any request.
- Store API tokens with 0600 permissions and compare bearer tokens in constant time.
- Record degraded Landlock enforcement in audit events.

[Unreleased]: https://github.com/carloslurquim/c-model/compare/v0.1.0...HEAD
[0.1.2]: https://github.com/carloslurquim/c-model/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/carloslurquim/c-model/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/carloslurquim/c-model/compare/initial...v0.1.0
