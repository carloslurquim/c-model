# Changelog
All notable changes to C-Model (cml) are documented in this file.
The format is based on Keep a Changelog
(https://keepachangelog.com/en/1.1.0/) and this project adheres
to Semantic Versioning (https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.4] - 2026-01-01

### Added

- Add a 4TU-style README, issue forms, PR template, code of conduct, support routing, CODEOWNERS, supported-version security policy, and pip Dependabot coverage.
- Add a centralized, lazy CLI output layer with a semantic blue palette, aligned key-value and table primitives, and shared status messages.
- Add tests for stdout/stderr separation, JSON cleanliness, terminal capabilities, ASCII fallback, delayed spinner behavior, and real progress totals.
- Add opt-in `cml beta inspect` diagnostics and `cmodel.beta.inspect_environment()` with Beta stability warnings.

### Changed

- Make the bare `cml` welcome screen compact and metric-free; replace the large banner with a one-line wordmark.
- Send warnings, errors, diagnostics, metrics, spinners, and progress to stderr; keep stdout for results and JSON.
- Use `emit_json()` consistently so JSON responses remain one clean document without banners or styling.
- Refactor command output to shared primitives and import Rich only when styled terminal rendering is needed.
- Reorganize tests into `tests/core`, `tests/distribution`, and `tests/experimental` with shared helpers in `tests/support.py`.
- Replace stale `docs/perf` charts and data with `docs/experimental` documentation.
- Validate the release tag on manual release runs and remove manual PyPI publishing.

### Fixed

- Narrow module-level `@cap` declarations at call time so a caller's smaller scope cannot be bypassed.
- Align scheduler documentation with CM-E201 rejection of intervals shorter than 60 seconds.
- Enforce one JSON envelope for `config path --json` and `config show --json`, reject `config edit --json` with `CML-CFG-005`, and return structured errors from failed `run --json` and sandbox validation.
- Add `CML-CLI-001` and `CML-CLI-002` for CLI usage and unknown-command errors.
- Update the existing code review bot comment through the issue comment API URL instead of a PR-scoped comment URL.
- Remove invented pull progress totals and report percentages only from real completed and total values.
- Respect `NO_COLOR`, `TERM=dumb`, `--no-color`, `--plain`, `--quiet`, and reduced motion in terminal capability detection.
- Stop spinner and progress output from contaminating stdout and clean them up on failure and cancellation.
- Normalize `v` prefixes before building installer download URLs and test the exact URL.
- Include package artifacts in the release upload artifact and keep release publication idempotent.

## [0.3.3] - 2026-12-28

### Added

- Publish `cmodel-kit` to PyPI automatically on each published GitHub release using a `PYPI_TOKEN` repository secret and a modular publish script.
- Make GitHub release publication idempotent and include package artifacts in release checksums.

### Fixed

- Pass `--repo` in the release workflow so publication works without a checkout.
- Accept release checksum files that include a `dist/` path prefix.
- Publish `install.sh` as a release asset for direct installation.
- Reject empty, short, malformed, foreign-owned, or symlinked API token files and refuse invalid bearer headers.
- Normalize `v`-prefixed installer versions and require values for all installer options.
- Reject non-HTTP URL schemes under the network capability and compact banner without trailing blank lines.
- Detect bearer tokens and private keys in the code review bot.
- Split release build and publication permissions and publish checksums as release assets.

### Documentation

- Correct checksum guarantees, remove obsolete README markup, add `CONTRIBUTING.md`, and complete package metadata.
- Duplicate `Unreleased` sections are consolidated.

## [0.3.2] - 2026-12-27

### Fixed

- Handle unavailable namespaces without EOF errors and defer address-space limits in non-strict mode.
- Fix the sandbox timeout PID handoff type check and raise the `RLIMIT_NPROC` floor for shared runner process counts.
- Validate release versions before using them in installer paths.
- Build the bundle from the locked dependency set.
- Scope `RLIMIT_NPROC` to a private PID/user namespace; strict mode fails closed when unavailable.
- Add `cml sandbox --timeout` with process-group termination and a minimal, explicit environment policy.
- Make global and command-level JSON output consistent, including structured errors and exit status 5 for timeouts.
- Validate schedule intervals at registration and execution, and reject unknown task/run identifiers.
- Show archived and experimental commands consistently in global and command help.

### Added

- Add a free, dependency-free GitHub pull request review bot with documented rules.
- Verified `install.sh` with SHA-256 validation, atomic installation, and idempotent PATH management.
- Raise the spawn performance budget to 120 ms for private namespace setup.

## [0.3.1] - 2026-12-27

Relax requires-python to >=3.12; no 3.13/3.14 features are required
(PEP 695 type aliases need 3.12).

### Fixed

- Postpone annotations that reference type-only imports so the package imports on Python 3.12.
- Allow Landlock sandboxes to read system shared libraries when the interpreter runtime roots exclude `/usr`.

### Added

- Distributed on PyPI as `cmodel-kit`; the import remains `cmodel` and the CLI remains `cml`.
- Canonical ASCII banner is vendored into the package and printed by `cml version` and the interactive welcome screen.
- `cml version --check-github` checks the latest release behind an explicit flag with a short timeout and cached result.

### Security

- API UNIX socket targets are bound as socket paths instead of DNS hostnames.
- API token files reject symlinks; HTTP framing limits and bearer parsing are enforced.
- Python runner uses static capability manifests for kernel preflight and fails closed when active Landlock enforcement is unavailable.
- Nested capability scopes intersect with parent permissions; jobs require exec capability.

### Fixed

- Version display reads package metadata and appends the source Git SHA without network access or a runtime Git requirement.
- Status telemetry reports `n/a` when host counters are unreadable instead of crashing.
- API server binds a UNIX socket path correctly when `cml serve --socket` is used.
- Repository documentation now matches the implemented CLI, API, sandbox, and build paths.
- API bearer authentication strips HTTP header whitespace, accepting tokens over a real socket connection.
- `config path` prints the complete path without terminal line wrapping.
- LLM iterator propagates errors and cleans up worker threads on early close.
- `CMODEL_*` precedence, validated atomic config writes, scheduler policy restoration, and SQLite migrations.
- Release workflow runs the complete validation path and rejects empty release notes.

### Changed

- GitHub Pages and the static website builder are removed; repository Markdown is the documentation system.
- Documentation is organized through `docs/README.md` and includes an explicit API guide.
- Documentation distinguishes trusted library mode from kernel-enforced runner mode and corrects CM archive availability.
- GitHub Actions are pinned to reviewed immutable SHAs; Dependabot uses `uv`.
- Release validation checks tag, pyproject, package metadata, and changelog through one script; CI also builds and inspects the wheel and ZIP.
- Unused Playwright extra removed.

### Removed

- Pages deployment workflow, site sources, site build test, and site-only Markdown parser dependency.

### Planned

- Plan an agent loop behind the agent_loop experiment flag.
- Plan a Python plugin runtime behind the python_plugins experiment flag.
- Plan remote tools behind the remote_tools experiment flag.

## [0.3.0] - 2026-12-26

### Added

- Importable `cmodel` library with scoped capabilities, Ollama chat/streaming, filesystem, network, system, store, jobs, time, notify, config, and sandbox APIs.
- Sandboxed `cml run script.py` runner and public Python scripting reference.

### Changed

- Distribution and import package renamed to `cmodel`; the binary remains `cml`.
- Scheduler registers Python script units with explicit interval or cron options.
- Documentation, metrics, and examples use Python scripting.

### Removed

- Default CM repl and `.cm` runner surface; sources remain recoverable in `.internal/experimental/cm/`.

### Fixed

- Runner import, capability, environment, output, and archive boundaries are enforced.

## [0.2.3] - 2026-12-26

### Fixed

- Documentation links and configuration error taxonomy now match the implementation.
- Release workflow runs tests before packaging and attaches build metrics.
- Static documentation links resolve relative to their source pages.

### Changed

- CLI styling uses a blue palette while preserving semantic status colors and no-color behavior.
- Public documentation is consolidated; internal release state and duplicate performance notes are removed.
- Documentation links are kept relative; no dedicated link checker is configured.
- CI produces privacy-safe build metrics SVG artifacts; releases include the SVG.
- Synthetic performance estimator documents approximate target scaling without host details.

## [0.2.2] - 2026-12-26

### Fixed

- Streaming returned only the first chunk when tokens arrived slowly; metrics were `n/a`.
- `model list` and `ps` showed raw byte counts; sizes are now human-readable and absent VRAM is `n/a`.
- `experiments` table columns were misaligned.
- `CML-LLM-*` error codes were undocumented.

### Changed

- README installation reflects that PyPI publication is pending and uses the release zip.
- `service` is hidden from help and gated behind `[experiments] jobs`; `bench` remains removed.

## [0.2.1] - 2026-12-26

### Fixed

- `cml service` dispatch now reaches its implementation instead of returning "not implemented".
- `cml bench` removed as dead code; its functionality is provided by `scripts/perf_gate.py`.
- Filename constants derived from one source; no hardcoded paths remain for model files or config files.

### Changed

- Site version string read from release metadata; no hardcoded `0.1.3` reference remains.
- ADR 0017 records that the Python pivot and CM archive are planned for v0.3.0, not v0.2.0.
- Zip slack percentage reconciled to 20 percent across docs and enforcement (was 30 percent in one ADR).

## [0.2.0] - 2026-12-26

### Removed

- TUI disabled; code moved to `experimental/tui/`; `textual` removed from runtime dependencies.
- Bare `INFO` line leak on gated commands.

### Changed

- Default `cml` (no args) prints welcome + status; no TUI launch.
- CLI styling: colors, tables, help formatting; error format `error[CODE]: message` on stderr; `--help` marks experimental commands with `(experimental)`.
- Error taxonomy split: `CM-E702` reserved for strict-mode kernel sandbox rejection; `CML-CFG-001..004` for capability, config, and CLI validation; `CML-E010` for gated features.
- Spinners and progress bars in `ask`, `pull`, `run`; disabled in non-TTY, `NO_COLOR=1`, `CML_REDUCED_MOTION=1`.
- Streaming in `ask` shows tokens live.
- CLI-level error codes reclassified per the taxonomy above.

### Fixed

- Grandchild-kill race in sandbox tests.

## [0.1.3] - 2026-12-26

### Security

- Set `PR_SET_NO_NEW_PRIVS` before Landlock or seccomp and fail closed with CM-E704 when it cannot be set.
- Distinguish disabled, unavailable, degraded, and strict Landlock states; interpreter capability denials remain authoritative.
- Record seccomp as unavailable when libseccomp is absent; install the filter before script execution when active.
- Recheck the network allowlist on every redirect and require `allow_js` for `browser.eval_js`.
- Resolve sandbox strictness with one CLI > environment > TOML > default order.
- Verify scheduled script hashes before each run and claim runs in one SQLite transaction.

### Fixed

- Evaluate conditions once and skip untaken `and`, `or`, and conditional branches.
- Propagate `return`, `break`, and `continue` through `try` blocks.
- Use one builtin registry across parser, typechecker, and interpreter.
- Parse five-field cron expressions and apply deterministic per-task jitter.
- Kill child process groups with SIGTERM then SIGKILL; recover stale runs at daemon start.
- Keep the asyncio scheduler loop responsive with a worker thread.

### Changed

- Gate browser, jobs, and API integrations behind experiment flags that are off by default; jobs remain sequential and experimental.
- Describe gated integrations, scheduler behavior, and security enforcement in the public docs.
- Remove host load averages, core counts, kernel strings, and distribution names from public performance artifacts.
- Scope reduced: browser CDP and the loopback API are experimental opt-ins in 0.1.3.

### Removed

- Remove the unimplemented `install` command and the dead Playwright backend.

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

[Unreleased]: https://github.com/carloslurquim/c-model/compare/v0.3.4...HEAD
[0.3.4]: https://github.com/carloslurquim/c-model/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/carloslurquim/c-model/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/carloslurquim/c-model/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/carloslurquim/c-model/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/carloslurquim/c-model/compare/v0.2.3...v0.3.0
[0.2.3]: https://github.com/carloslurquim/c-model/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/carloslurquim/c-model/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/carloslurquim/c-model/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/carloslurquim/c-model/compare/v0.1.3...v0.2.0
[0.1.3]: https://github.com/carloslurquim/c-model/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/carloslurquim/c-model/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/carloslurquim/c-model/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/carloslurquim/c-model/compare/initial...v0.1.0
