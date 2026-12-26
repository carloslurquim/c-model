# Security model

C-Model checks capabilities at call time. Python runner scripts execute in
spawned children with a minimal environment, rlimits, and audit records.
`PR_SET_NO_NEW_PRIVS` is set before Landlock or seccomp. Failure is fatal with
CM-E704.

Sandbox strictness uses one order: CLI flag, environment, TOML, then default.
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
| Disabled by config | `landlock: disabled` | No kernel call; interpreter checks and rlimits remain |
| ABI unavailable | `landlock: unavailable` | Interpreter checks, rlimits, optional seccomp remain |
| Ruleset or rules rejected | `landlock: degraded` with errno | Interpreter checks, rlimits, optional seccomp remain |
| Rules accepted | `landlock: active abi N` | Kernel FS/TCP rules active |
| Strict mode with degradation | CM-E702 | Fail closed before script work |
| Strict mode with disabled config | CM-E701 | Fail closed before script work |

Seccomp is optional. When libseccomp is missing, the audit event records
`seccomp: unavailable` and does not claim enforcement. When active, the filter
is installed before the script runs.

Capability denial is always `CM-E401` through `CM-E406`. It is never masked by
a sandbox status. Audit events record script hash, capability decisions,
timestamps, enforcement status, and error codes. Secret values are not logged
by default.

`CML-E010` reports a feature gated behind an experiment flag. It exits 3.
`CM-E702` remains reserved for sandbox policy rejection in strict mode.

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
