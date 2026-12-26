"""Sequential experimental Python job execution through the runner supervisor."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from ._sandbox.policy import CapabilitySet
from .capabilities import current_caps, require_cap, runner_active
from .config import LimitsConfig, load_config
from .errors import CmError, CmlError
from .runtime.protocol import ScriptRequest
from .runtime.supervisor import Supervisor

if TYPE_CHECKING:
    from .runtime.protocol import Message

_RUNS: dict[str, dict[str, object]] = {}


def _jobs_enabled() -> bool:
    """Return whether the jobs experiment is enabled in the current environment."""
    return bool(load_config(env=os.environ, create=False).experiments.jobs)


def spawn(
    path: str | Path, *, args: list[str] | None = None, timeout_s: float | None = None
) -> str:
    require_cap("exec")
    if runner_active():
        raise CmError("CM-E706", "jobs.spawn is unavailable in runner mode")
    if not _jobs_enabled():
        raise CmlError("CML-E010", "jobs.spawn is experimental; set [experiments] jobs = true")
    script_path = Path(path).resolve(strict=True)
    run_id = uuid.uuid4().hex
    logs: dict[str, list[str]] = {"stdout": [], "stderr": []}

    def on_message(message: Message) -> None:
        if message.type == "Log":
            stream = "stderr" if message.payload.get("stream") == "stderr" else "stdout"
            logs[stream].append(str(message.payload.get("text", "")))

    request = ScriptRequest(
        id=run_id,
        operation="python.run",
        args=[str(script_path), *(args or [])],
        policy=current_caps() or CapabilitySet(),
        limits=LimitsConfig(),
        script_dir=str(script_path.parent),
        cwd=str(Path.cwd()),
        timeout_s=timeout_s or 60,
        strict_sandbox=True,
    )
    result = Supervisor(on_message=on_message).submit(request)
    _RUNS[run_id] = {
        "id": run_id,
        "state": "ok" if result.ok else "error",
        "exit_code": 0 if result.ok else 1,
        "stdout": "".join(logs["stdout"]),
        "stderr": "".join(logs["stderr"]),
    }
    return run_id


def wait(run_id: str) -> dict[str, object]:
    try:
        return dict(_RUNS[run_id])
    except KeyError as exc:
        raise CmError("CM-E501", f"unknown run: {run_id}") from exc
