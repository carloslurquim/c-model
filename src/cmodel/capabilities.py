"""Scoped capabilities for library and sandboxed runner calls."""

from __future__ import annotations

import contextvars
import functools
import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any, ParamSpec, TypeVar, cast

from ._sandbox.policy import CapabilitySet, authorize_fs_read, authorize_fs_write, authorize_net
from .errors import CmError

P = ParamSpec("P")
R = TypeVar("R")
_CAPS: contextvars.ContextVar[CapabilitySet | None] = contextvars.ContextVar("caps", default=None)
_RUNNER: contextvars.ContextVar[bool] = contextvars.ContextVar("runner", default=False)
_BASE: contextvars.ContextVar[Path | None] = contextvars.ContextVar("base", default=None)


def cap(**capabilities: object) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Declare a narrowing capability scope for a synchronous or async call."""
    values = dict(capabilities)
    for key in ("fs_read", "fs_write"):
        value = values.get(key)
        if isinstance(value, list):
            values[key] = [str(item) for item in value]
    declared = CapabilitySet.from_mapping(values)

    def decorator(function: Callable[P, R]) -> Callable[P, R]:
        if inspect.iscoroutinefunction(function):

            @functools.wraps(function)
            async def async_wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
                parent = _CAPS.get()
                policy = (
                    declared
                    if parent is None
                    else parent.intersect(declared, _BASE.get() or Path.cwd())
                )
                token = _CAPS.set(policy)
                try:
                    return await function(*args, **kwargs)
                finally:
                    _CAPS.reset(token)

            return cast(Callable[P, R], async_wrapper)

        @functools.wraps(function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            parent = _CAPS.get()
            policy = (
                declared
                if parent is None
                else parent.intersect(declared, _BASE.get() or Path.cwd())
            )
            token = _CAPS.set(policy)
            try:
                return function(*args, **kwargs)
            finally:
                _CAPS.reset(token)

        return wrapper

    return decorator


def current_caps() -> CapabilitySet | None:
    return _CAPS.get()


def runner_active() -> bool:
    """Return True inside a sandboxed runner scope."""
    return _RUNNER.get()


def runner_scope(base: Path) -> tuple[contextvars.Token[bool], contextvars.Token[Path | None]]:
    return _RUNNER.set(True), _BASE.set(base)


def require_cap(kind: str, target: str | None = None) -> Path | None:
    """Authorize a public builtin before touching its target resource."""
    policy = _CAPS.get()
    if policy is None:
        if _RUNNER.get():
            raise CmError("CM-E706", "missing @cap capability declaration")
        return Path(target).resolve() if target is not None else None
    if kind == "fs_read":
        return authorize_fs_read(policy, target or ".", _BASE.get() or Path.cwd())
    if kind == "fs_write":
        return authorize_fs_write(policy, target or ".", _BASE.get() or Path.cwd())
    if kind == "net":
        authorize_net(policy, target or "")
        return None
    codes = {"llm": "CM-E403", "exec": "CM-E404", "notify": "CM-E406", "store": "CM-E407"}
    if not policy.requires(kind):
        raise CmError(codes[kind], f"{kind} access denied")
    return None
