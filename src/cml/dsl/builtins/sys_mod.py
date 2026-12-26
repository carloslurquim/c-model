"""System telemetry and process builtins."""

from __future__ import annotations

import subprocess
from typing import Any

from ...errors import CmError
from ...sandbox.policy import authorize_capability
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one sys builtin."""
    import psutil  # type: ignore[import-untyped]  # psutil ships no typing stubs

    if name == "cpu_percent":
        return float(psutil.cpu_percent(float(args[0]) if args else 0.3))
    if name == "memory_percent":
        return float(psutil.virtual_memory().percent)
    if name == "disk_usage":
        usage = psutil.disk_usage(str(args[0]) if args else ".")
        return {
            "total": float(usage.total),
            "used": float(usage.used),
            "free": float(usage.free),
            "percent": float(usage.percent),
        }
    if name == "loadavg":
        return [float(value) for value in psutil.getloadavg()]
    if name == "cpu_temp":
        sensors = psutil.sensors_temperatures()
        for entries in sensors.values():
            if entries and entries[0].current is not None:
                return float(entries[0].current)
        return None
    if name == "processes":
        limit = int(args[0]) if args else 10
        processes = []
        for process in psutil.process_iter(["pid", "name", "cpu_percent"]):
            processes.append(
                {
                    "pid": process.info.get("pid"),
                    "name": process.info.get("name"),
                    "cpu": process.info.get("cpu_percent"),
                }
            )
            if len(processes) >= limit:
                break
        return processes
    if name == "exec":
        authorize_capability(context.policy, "exec")
        if (
            not args
            or not isinstance(args[0], list)
            or any(not isinstance(item, str) for item in args[0])
        ):
            raise CmError("CM-E504", "sys.exec requires an argv list of strings")
        timeout = float(args[1]) / 1000 if len(args) > 1 else 30.0
        try:
            result = subprocess.run(
                args[0],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CmError("CM-E505", f"subprocess failed: {exc}") from exc
        return {
            "exit_code": result.returncode,
            "stdout": result.stdout[:65536],
            "stderr": result.stderr[:65536],
        }
    raise CmError("CM-E504", f"unknown sys builtin: {name}")
