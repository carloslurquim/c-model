"""Browser builtins, backed by the CDP backend in M6."""

from __future__ import annotations

from typing import Any

from ...errors import CmError
from ...sandbox.policy import authorize_capability
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one browser builtin through the active backend."""
    authorize_capability(context.policy, "browser")
    backend = context.config.get("browser_backend")
    if backend is None:
        raise CmError("CM-E504", "browser backend is unavailable")
    return backend.call(name, args)
