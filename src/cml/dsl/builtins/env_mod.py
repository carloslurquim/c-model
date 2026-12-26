"""Explicitly allowed environment reads."""

from __future__ import annotations

from typing import Any

from ...errors import CmError
from ...sandbox.policy import authorize_capability
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Read one explicitly allowed environment variable."""
    if name != "get":
        raise CmError("CM-E504", f"unknown env builtin: {name}")
    key = str(args[0])
    if key not in context.policy.env_read:
        raise CmError("CM-E405", f"env read denied for {key}")
    authorize_capability(context.policy, "env_read")
    return context.env.get(key)
