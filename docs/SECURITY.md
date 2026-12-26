# C-Model security model

## Threat model

Untrusted `.cm` scripts, model output attempting tool misuse, prompt injection
from files or web content, and accidental destructive automation.

## Layers

1. Static capability checks reject undeclared namespaces before execution.
2. Runtime capability checks canonicalize paths and authorize network hosts.
3. Scripts run in spawned child processes with a minimal environment.
4. `prctl(PR_SET_NO_NEW_PRIVS)`, Landlock rules, rlimits, and optional
   libseccomp hardening are applied in the child.
5. Parent deadlines cancel, then kill after 500 ms. Output is size-bounded.

## Sandbox matrix

| State | Recorded value | Behavior |
| --- | --- | --- |
| Disabled by config | `landlock: disabled` | No kernel call; interpreter checks and rlimits remain |
| ABI unavailable | `landlock: unavailable` | Interpreter checks, rlimits, optional seccomp remain |
| Ruleset or rules rejected | `landlock: degraded` with errno | Interpreter checks, rlimits, optional seccomp remain |
| Rules accepted | `landlock: active abi N` | Kernel FS/TCP rules active |
| Strict mode with degradation | CM-E702 | Fail closed before script work |
| Strict mode with disabled config | CM-E701 | Fail closed before script work |

Capability denial is always `CM-E401` through `CM-E406`. It is never masked by
a sandbox status.

This build host reports ABI 10 but rejects add-rule with EINVAL, so A4 and A5
are enforced before I/O and the degradation is recorded in the audit log.

Audit events record script hash, capability decisions, timestamps, enforcement
status, and error codes. Secret values are never logged by default.
