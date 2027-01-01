# Security model

## Trust model

C-Model checks capabilities at call time in library mode and enforces kernel
restrictions in runner mode. Library mode (`import cmodel`) is intended for
trusted applications and is unsandboxed. Runner mode executes untrusted or
unreviewed Python files in a spawned child; it must not be treated as equivalent.

Python runner scripts execute in
spawned children with a minimal environment, rlimits, and audit records.
Each child enters a private user and PID namespace before Landlock, seccomp,
and rlimits are applied. `RLIMIT_NPROC` is therefore scoped to sandbox
descendants instead of the shared desktop UID. When namespaces are
unavailable, strict execution fails with CM-E709 and non-strict `cml sandbox`
reports `RLIMIT_NPROC: unavailable (shared uid)` rather than claiming a limit.
Before execution, a static AST manifest collects literal `@cap` declarations;
Landlock receives their union. Nested scopes intersect with the parent and
cannot broaden it. Dynamic decorator values are rejected.

Runner mode requires active Landlock filesystem enforcement. Unavailable,
degraded, or disabled enforcement fails closed with CM-E702, even when strict
mode is off. Python stdlib and `cmodel` internal modules are not a security
boundary: direct `open`, `pathlib`, `os`, `ctypes`, sockets, or subprocess calls
cannot be contained by wrapper checks alone. Under active Landlock the kernel
denies filesystem access outside the declared roots even when a script calls
`open`, `libc.open`, `libc.openat`, or the raw `openat` syscall directly.

## Enforcement states

Network hostname allowlists are interpreter-level only and are rejected during
static runner analysis with CML-CFG-003 because Landlock cannot enforce
hostnames or DNS resolution. An empty `net=[]` declaration denies TCP through
kernel rules; `net=True` leaves TCP unrestricted. Unsupported or failed
network restrictions are reported as degraded and fail closed in runner mode.
`PR_SET_NO_NEW_PRIVS` is set before Landlock or seccomp. Failure is fatal with
CM-E704.

The explicit `cml sandbox` command retains strictness precedence: CLI flag,
environment, TOML, then default. Python runner and scheduled Python units
always require active enforcement.
The sandbox command starts children with `PATH=/usr/bin:/bin`, `HOME` set to
the working directory, and `LANG=C.UTF-8`. Additional variables require
`--env NAME` or `[sandbox] env_passthrough`; `LD_*`, `PYTHON*`, `CML_*`, and
`CMODEL_*` are never passed through. With active Landlock, `/proc` is outside
the permitted roots, so `/proc/self/status` is intentionally unreadable.
Capability denials fail with CM-E401 through CM-E407 and
are never reported as sandbox errors.

Network redirects are rechecked against the allowlist before each new
connection. A redirect from an allowed host to a denied host fails with
CM-E402.

Scheduled tasks store a SHA-256 hash at registration. Each run verifies the
file again and fails with CM-E705 when it changed. Run claims use one SQLite
transaction, so two schedulers cannot both execute the same task.

| State | Recorded value | Behavior |
| --- | --- | --- |
| Disabled by config | `landlock: disabled` | Python runner fails closed with CM-E702 |
| ABI unavailable | `landlock: unavailable` | Python runner fails closed with CM-E702 |
| Ruleset or rules rejected | `landlock: degraded` with errno | Python runner fails closed with CM-E702 |
| Rules accepted | `landlock: active abi N` | Kernel FS rules active; TCP state in `network` |
| Network restriction unsupported | `landlock: degraded` | Runner fails closed with CM-E702 |
| Strict mode with degradation | CM-E702 | Fail closed before script work |
| Strict mode with disabled config | CM-E701 | Fail closed before script work |

## Seccomp

Release `SHA256SUMS` files verify artifact integrity against the published
checksum. A checksum is not a signature or proof of publisher authenticity.
Download installers and checksums from the official HTTPS release page.

Seccomp is optional. When libseccomp is missing, the audit event records
`seccomp: unavailable` and does not claim enforcement. When active, the filter
is installed before the script runs.

## Capability errors

Capability denial is `CM-E401` through `CM-E407`. It is never masked by
a sandbox status. Audit events record script hash, capability decisions,
timestamps, enforcement status, and error codes. Secret values are not logged
by default.

## Scheduled execution

Scheduled Python units use the same manifest, capability policy, and active
Landlock requirement as `cml run`. Registration stores the script hash and
declared policy; execution verifies the hash and restores the stored policy.
A modified file fails with CM-E705 before execution.

## Error taxonomy

`CML-E010` reports a feature gated behind an experiment flag. It exits 3.
`CM-E702` reports sandbox policy rejection or unavailable required enforcement.

| Code | Meaning | Exit |
| --- | --- | --- |
| CML-LLM-001 | Ollama is unavailable, unreachable, or timed out | 3 |
| CML-LLM-002 | Requested model was not found | 2 |
| CML-LLM-003 | Ollama operation failed, including an invalid model tag during pull | 4 |
| CML-LLM-004 | Structured model output did not match the requested schema | 4 |
| CML-E010 | Feature gated behind an experiment flag | 3 |
| CML-CFG-001 | Unknown config key, experiment, or capability | 1 |
| CML-CFG-002 | Invalid config value or CLI input | 1 |
| CML-CFG-003 | Invalid config selection or combination | 1 |
| CML-CFG-004 | Config file cannot be read | 1 |
| CML-CLI-001 | Invalid CLI input or usage | 1 |
| CML-CLI-002 | Requested command was not found | 2 |
| CM-E401 | Filesystem read or write denied | 6 |
| CM-E402 | Network or redirect host denied | 6 |
| CM-E403 | LLM capability denied | 6 |
| CM-E404 | Exec capability denied | 6 |
| CM-E405 | Environment capability denied | 6 |
| CM-E406 | Notify capability denied | 6 |
| CM-E407 | Store capability denied | 6 |
| CM-E706 | Runner call missing `@cap` | 4 |
| CM-E707 | Non-stdlib/non-cmodel import denied | 3 |
| CM-E708 | Legacy CM or unsupported script suffix | 1 |

Experimental API authentication errors are documented in [API](api.md).
