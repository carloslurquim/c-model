"""Capability-checked builtins executed inside the sandboxed child."""

from __future__ import annotations

import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .._sandbox.policy import authorize_capability, authorize_fs_read, authorize_net
from ..errors import CmError
from .protocol import ScriptRequest, ScriptResult

_RESPONSE_CAP = 512 * 1024
_OUTPUT_CAP = 1024 * 1024


def _clamp(value: Any, cap: int) -> Any:
    """Truncate a text value with an explicit marker."""
    if isinstance(value, str) and len(value) > cap:
        return value[:cap] + f"\n[truncated {len(value) - cap} bytes]"
    return value


def _spin(request: ScriptRequest) -> str:
    """Run a bounded loop so step and wall limits can be tested."""
    steps = 0
    deadline = time.monotonic() + request.limits.max_wall_ms / 1000
    while True:
        steps += 1
        if steps > request.limits.max_steps:
            raise CmError(
                "CM-E601",
                "step limit reached",
                note=f"max_steps={request.limits.max_steps}",
            )
        if time.monotonic() > deadline:
            raise CmError(
                "CM-E601",
                "step limit reached before wall deadline",
                note=f"max_steps={request.limits.max_steps}",
            )
    return str(steps)


def _read_text(request: ScriptRequest) -> str:
    """Read a text file only after the fs_read capability check."""
    path = authorize_fs_read(request.policy, str(request.args[0]), Path(request.script_dir))
    return path.read_text(encoding="utf-8")


def _net_get(request: ScriptRequest) -> dict[str, Any]:
    """Fetch a URL only after the net capability check."""
    url = str(request.args[0])
    authorize_net(request.policy, url)
    try:
        from ..net import authorized_opener

        with authorized_opener().open(url, timeout=15.0) as response:
            body = response.read(_RESPONSE_CAP + 1)
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        raise CmError("CM-E504", f"external call failed: {exc}") from exc
    return {
        "status": 200,
        "text": _clamp(body.decode("utf-8", errors="replace"), _RESPONSE_CAP),
    }


def execute(request: ScriptRequest) -> ScriptResult:
    """Execute one operation and return a size-bounded typed result."""
    started = time.monotonic()
    try:
        operation = request.operation
        if operation == "echo":
            value: Any = request.args[0] if request.args else ""
        elif operation == "spin":
            value = _spin(request)
        elif operation == "fs.read_text":
            value = _read_text(request)
        elif operation == "net.get":
            value = _net_get(request)
        elif operation == "llm.ask":
            authorize_capability(request.policy, "llm")
            raise CmError("CM-E504", "llm builtin requires the M1 client adapter")
        elif operation == "python.run":
            _python_run(request)
            value = None
        elif operation == "exec.run":
            authorize_capability(request.policy, "exec")
            import subprocess

            completed = subprocess.run(
                request.args, capture_output=True, text=True, timeout=request.timeout_s, check=False
            )
            value = {
                "exit_code": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        else:
            raise CmError("CM-E504", f"unknown operation: {operation}")
        return ScriptResult(
            ok=True,
            value=_clamp(value, _OUTPUT_CAP),
            metrics={"elapsed_ms": (time.monotonic() - started) * 1000},
        )
    except CmError as exc:
        return ScriptResult(
            ok=False,
            error={"code": exc.code, "message": exc.message},
            metrics={"elapsed_ms": (time.monotonic() - started) * 1000},
        )
    except Exception as exc:
        return ScriptResult(
            ok=False,
            error={"code": "CM-E504", "message": str(exc)},
            metrics={"elapsed_ms": (time.monotonic() - started) * 1000},
        )


def _python_run(request: ScriptRequest) -> None:
    """Execute a Python file with restricted imports and runner capabilities."""
    import builtins
    import runpy
    import sys

    from ..capabilities import runner_scope

    original_import: Any = builtins.__import__

    def guarded_import(
        name: str,
        globals: dict[str, Any] | None = None,
        locals: dict[str, Any] | None = None,
        fromlist: tuple[str, ...] = (),
        level: int = 0,
    ) -> Any:
        if level:
            args = (globals, locals, fromlist, level)
            return original_import(name, *args)
        filename = str((globals or {}).get("__file__", ""))
        package_root = str(Path(__file__).resolve().parent.parent)
        if filename.startswith(package_root + os.sep):
            return original_import(name, globals, locals, fromlist, level)
        root = name.partition(".")[0]
        if root not in sys.stdlib_module_names and root != "cmodel":
            raise CmError("CM-E707", f"import denied: {root}; only stdlib and cmodel are allowed")
        return original_import(name, globals, locals, fromlist, level)

    tokens = runner_scope(Path(request.script_dir))
    builtins.__import__ = guarded_import  # type: ignore[assignment]
    os.environ.clear()
    os.environ.update({"PATH": "/usr/bin:/bin", "HOME": request.cwd, "LANG": "C.UTF-8"})
    if request.state_db:
        os.environ["CMODEL_STATE_DB"] = request.state_db
    for key, value in request.config.items():
        if key == "ollama_host":
            os.environ["CMODEL_OLLAMA_HOST"] = str(value)
    try:
        runpy.run_path(str(request.args[0]), run_name="__main__")
    finally:
        builtins.__import__ = original_import
        from .. import capabilities

        capabilities._RUNNER.reset(tokens[0])
        capabilities._BASE.reset(tokens[1])
