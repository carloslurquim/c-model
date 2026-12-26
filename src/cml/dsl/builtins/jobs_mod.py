"""Jobs builtins executed through the interpreter's task callback."""

from __future__ import annotations

from typing import Any

from ...errors import CmError, CmlError
from . import BuiltinContext


def call(kind: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one jobs builtin through context callbacks."""
    if not context.config.get("experiment_jobs", False):
        raise CmlError("CML-E010", "jobs.spawn is experimental; set [experiments] jobs = true")
    callback = context.job_handles.get("callback")
    if kind == "spawn":
        if callback is None or not callable(callback):
            raise CmError("CM-E504", "jobs.spawn requires an interpreter callback")
        name = str(args[0])
        values = list(args[1]) if len(args) > 1 and isinstance(args[1], list) else []
        handle = str(len(context.job_handles))
        context.job_handles[handle] = callback(name, values)
        return handle
    if kind == "await":
        handle = str(args[0])
        if handle not in context.job_handles:
            raise CmError("CM-E504", f"unknown job handle: {handle}")
        return context.job_handles[handle]
    if kind == "gather":
        return [context.job_handles.get(str(handle)) for handle in args[0]]
    raise CmError("CM-E504", f"unknown jobs builtin: {kind}")
