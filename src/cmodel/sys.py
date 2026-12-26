"""Host telemetry and bounded subprocess execution."""

import errno
import os
import signal
import subprocess
from collections.abc import Callable

from .capabilities import require_cap

_PERMISSION_ERRNOS = frozenset({errno.EACCES, errno.EPERM})


def _optional_percent(read: Callable[[], float]) -> float | None:
    try:
        return read()
    except OSError as exc:
        if exc.errno not in _PERMISSION_ERRNOS:
            raise
        return None


def cpu_percent(interval_s: float | None = None) -> float | None:
    import psutil  # type: ignore[import-untyped]

    return _optional_percent(lambda: float(psutil.cpu_percent(interval=interval_s)))


def memory_percent() -> float | None:
    import psutil

    return _optional_percent(lambda: float(psutil.virtual_memory().percent))


def exec(argv: list[str], *, timeout_s: float | None = None) -> int:
    require_cap("exec")
    process = subprocess.Popen(argv, start_new_session=True)
    try:
        return process.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise
