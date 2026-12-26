"""Browser builtins, backed by the CDP backend in M6."""

from __future__ import annotations

from typing import Any

from ...errors import CmError, CmlError
from ...sandbox.policy import authorize_capability
from . import BuiltinContext


def _enabled(context: BuiltinContext) -> None:
    """Require the browser experiment to be enabled."""
    if not context.config.get("experiment_browser", False):
        raise CmlError(
            "CML-E010", "browser is experimental; set [experiments] browser = true"
        )


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one browser builtin through the active backend."""
    _enabled(context)
    authorize_capability(context.policy, "browser")
    if name == "eval_js" and not context.policy.allow_js:
        raise CmError("CM-E406", "eval_js requires allow_js")
    backend = context.config.get("browser_backend")
    if backend is None:
        raise CmError("CM-E504", "browser backend is unavailable")
    return backend.call(name, args)
