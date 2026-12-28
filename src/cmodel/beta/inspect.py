"""Beta environment inspection with stable, machine-readable output."""

from __future__ import annotations

import platform
from pathlib import Path
from typing import Any

from ..version import release_version


def inspect_environment(config_path: Path | None = None) -> dict[str, Any]:
    """Return non-secret diagnostics for the current installation."""
    from .._sandbox.landlock import probe_rules
    from .._sandbox.linux import host_status, pid_namespace_capable
    from ..experiments import EXPERIMENTS

    return {
        "version": release_version(),
        "beta": True,
        "stability": "unstable; API may change",
        "platform": platform.system(),
        "sandbox": {
            "host": host_status(),
            "rules": probe_rules(),
            "pid_namespace": pid_namespace_capable(),
        },
        "experiments": sorted(EXPERIMENTS),
        "config_file": str(config_path) if config_path is not None else None,
    }
