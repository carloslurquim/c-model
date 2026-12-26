"""JSON builtins."""

from __future__ import annotations

import json
from typing import Any

from ...errors import CmError
from ..runtime_values import from_json, to_json


def call(name: str, args: list[Any]) -> Any:
    """Dispatch one json builtin."""
    from ...sandbox.policy import CapabilitySet

    del CapabilitySet
    if name == "encode":
        return json.dumps(to_json(args[0]), separators=(",", ":"))
    if name == "decode":
        try:
            return from_json(json.loads(str(args[0])))
        except ValueError as exc:
            raise CmError("CM-E504", f"invalid JSON: {exc}") from exc
    raise CmError("CM-E504", f"unknown json builtin: {name}")
