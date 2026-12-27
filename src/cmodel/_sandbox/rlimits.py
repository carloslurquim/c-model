"""Child-process resource limits."""

from __future__ import annotations

import math
import resource
from collections.abc import Mapping
from typing import Any

_MB = 1024 * 1024


def apply(limits: Mapping[str, Any]) -> dict[str, str]:
    """Apply rlimits in the child; RLIMIT_CPU is not a wall-clock timeout."""
    status: dict[str, str] = {}
    values: dict[int, int] = {
        resource.RLIMIT_AS: int(limits.get("max_memory_mb", 256)) * _MB,
        resource.RLIMIT_CPU: math.ceil(float(limits.get("max_wall_ms", 60_000)) / 1000) + 1,
        resource.RLIMIT_FSIZE: int(limits.get("max_output_bytes", 1_048_576)),
        resource.RLIMIT_NOFILE: 64,
    }
    for key, value in values.items():
        name = str(key)
        try:
            resource.setrlimit(key, (value, value))
        except (OSError, ValueError):
            status[name] = "unavailable"
    nproc = int(limits.get("max_spawned_jobs", 4)) + 2
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (nproc, nproc))
    except (OSError, ValueError):
        status["RLIMIT_NPROC"] = "unavailable"
    return status
