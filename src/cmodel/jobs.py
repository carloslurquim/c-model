"""Sequential experimental Python job execution."""

import subprocess
import sys
import uuid
from pathlib import Path

from .errors import CmError

_RUNS: dict[str, dict[str, object]] = {}


def spawn(
    path: str | Path, *, args: list[str] | None = None, timeout_s: float | None = None
) -> str:
    run_id = uuid.uuid4().hex
    result = subprocess.run(
        [sys.executable, str(path), *(args or [])],
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    _RUNS[run_id] = {
        "id": run_id,
        "state": "ok" if result.returncode == 0 else "error",
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }
    return run_id


def wait(run_id: str) -> dict[str, object]:
    try:
        return dict(_RUNS[run_id])
    except KeyError as exc:
        raise CmError("CM-E501", f"unknown run: {run_id}") from exc
