"""Child-process resource limits."""

from __future__ import annotations

import math
import resource
from collections.abc import Mapping
from typing import Any

from ..errors import CmError

_MB = 1024 * 1024
_MIN_ADDRESS_SPACE_MB = 1024


def apply(
    limits: Mapping[str, Any], *, pid_isolated: bool = False, strict: bool = False
) -> dict[str, str]:
    """Apply rlimits in the child; RLIMIT_CPU is not a wall-clock timeout."""
    status: dict[str, str] = {}
    values: dict[int, int] = {
        resource.RLIMIT_AS: max(_MIN_ADDRESS_SPACE_MB, int(limits.get("max_memory_mb", 256))) * _MB,
        resource.RLIMIT_CPU: math.ceil(float(limits.get("max_wall_ms", 60_000)) / 1000) + 1,
        resource.RLIMIT_FSIZE: int(limits.get("max_output_bytes", 1_048_576)),
        resource.RLIMIT_NOFILE: 64,
    }
    for key, value in values.items():
        name = str(key)
        if key == resource.RLIMIT_AS and not strict:
            status[name] = "deferred (non-strict)"
            continue
        try:
            resource.setrlimit(key, (value, value))
        except (OSError, ValueError):
            status[name] = "unavailable"
    if not pid_isolated:
        status["RLIMIT_NPROC"] = "unavailable (shared uid)"
        if strict:
            raise CmError("CM-E709", "process limits require a private PID namespace")
        return status
    if not strict:
        status["RLIMIT_NPROC"] = "deferred (non-strict)"
        return status
    nproc = max(128, int(limits.get("max_spawned_jobs", 4)) + 2)
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (nproc, nproc))
    except (OSError, ValueError) as exc:
        status["RLIMIT_NPROC"] = "unavailable"
        if strict:
            raise CmError(
                "CM-E709", "RLIMIT_NPROC could not be applied in the PID namespace"
            ) from exc
    return status
