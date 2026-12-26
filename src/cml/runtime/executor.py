"""Capability-checked builtins executed inside the sandboxed child."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from ..errors import CmError
from ..sandbox.policy import authorize_capability, authorize_fs_read, authorize_net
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
        with urllib.request.urlopen(url, timeout=15.0) as response:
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
        elif operation == "cm.run":
            from ..dsl import builtins
            from ..dsl.interpreter import run_program
            from ..dsl.parser import parse
            from ..dsl.typesys import check

            source = str(request.args[0])
            flow_name = request.args[1] if len(request.args) > 1 and request.args[1] else None
            script_args = request.args[2] if len(request.args) > 2 else {}
            program = parse(source, "<script>")
            check(program, request.policy)
            context = builtins.BuiltinContext(
                policy=request.policy,
                limits=request.limits,
                script_dir=Path(request.script_dir),
                cwd=Path(request.cwd),
                state_db=Path(request.state_db)
                if request.state_db
                else Path(request.script_dir) / "state.db",
                script_hash=request.script_hash,
                config=dict(request.config),
                env={},
                clock=time.monotonic,
            )
            context.env.update(request.config.get("env") or {})
            value = run_program(
                program,
                context,
                flow_name=str(flow_name) if flow_name is not None else None,
                script_args=dict(script_args) if isinstance(script_args, dict) else {},
            )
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
