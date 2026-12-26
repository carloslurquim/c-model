"""Host telemetry and bounded subprocess execution."""

import os
import signal
import subprocess

from .capabilities import require_cap


def cpu_percent(interval_s: float | None = None) -> float:
    import psutil  # type: ignore[import-untyped]

    return float(psutil.cpu_percent(interval=interval_s))


def memory_percent() -> float:
    import psutil

    return float(psutil.virtual_memory().percent)


def exec(argv: list[str], *, timeout_s: float | None = None) -> int:
    require_cap("exec")
    process = subprocess.Popen(argv, start_new_session=True)
    try:
        return process.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise
