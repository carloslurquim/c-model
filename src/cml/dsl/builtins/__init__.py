"""Capability-checked CM builtins."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...config import LimitsConfig
from ...errors import CmError
from ...sandbox.policy import CapabilitySet


@dataclass(slots=True)
class BuiltinContext:
    """State shared by CM builtins during one run."""

    policy: CapabilitySet
    limits: LimitsConfig
    script_dir: Path
    cwd: Path
    state_db: Path
    script_hash: str
    config: dict[str, Any]
    env: dict[str, str]
    clock: Callable[[], float]
    notify_times: list[float] = field(default_factory=list)
    llm_calls: int = 0
    job_handles: dict[str, Any] = field(default_factory=dict)


def call(namespace: str, name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one builtin call after static and runtime capability checks."""
    from . import (
        env_mod,
        fs_mod,
        json_mod,
        llm_mod,
        net_mod,
        notify_mod,
        store_mod,
        sys_mod,
        time_mod,
    )

    if namespace == "json":
        return json_mod.call(name, args)
    handlers = {
        "sys": sys_mod.call,
        "fs": fs_mod.call,
        "net": net_mod.call,
        "llm": llm_mod.call,
        "time": time_mod.call,
        "notify": notify_mod.call,
        "store": store_mod.call,
        "env": env_mod.call,
    }
    handler = handlers.get(namespace)
    if handler is None:
        raise CmError("CM-E504", f"unknown namespace {namespace}")
    return handler(name, args, context)


def job_call(kind: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch jobs builtins through the interpreter callback."""
    from . import jobs_mod

    return jobs_mod.call(kind, args, context)


def string_call(name: str, args: list[Any]) -> Any:
    """Dispatch pure string builtins."""
    from . import text_mod

    return text_mod.call_string(name, args)


def math_call(name: str, args: list[Any]) -> Any:
    """Dispatch pure math builtins."""
    from . import text_mod

    return text_mod.call_math(name, args)


def browser_call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch browser builtins when the capability is enabled."""
    from . import browser_mod

    return browser_mod.call(name, args, context)
