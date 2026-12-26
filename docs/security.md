# Security model

C-Model checks capabilities statically and again at runtime. Scripts run in
spawned children with a minimal environment, rlimits, and audit records.

| State | Recorded value | Behavior |
| --- | --- | --- |
| Disabled by config | `landlock: disabled` | No kernel call; interpreter checks and rlimits remain |
| ABI unavailable | `landlock: unavailable` | Interpreter checks, rlimits, optional seccomp remain |
| Ruleset or rules rejected | `landlock: degraded` with errno | Interpreter checks, rlimits, optional seccomp remain |
| Rules accepted | `landlock: active abi N` | Kernel FS/TCP rules active |
| Strict mode with degradation | CM-E702 | Fail closed before script work |
| Strict mode with disabled config | CM-E701 | Fail closed before script work |

Capability denial is always `CM-E401` through `CM-E406`. It is never masked by
a sandbox status. Audit events record script hash, capability decisions,
timestamps, enforcement status, and error codes. Secret values are not logged
by default.
