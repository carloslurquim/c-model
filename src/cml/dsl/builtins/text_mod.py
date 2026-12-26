"""Pure string, math, and global helper builtins."""

from __future__ import annotations

import math
from typing import Any

from ...errors import CmError


def call_string(name: str, args: list[Any]) -> Any:
    """Dispatch one str builtin."""
    text = str(args[0]) if args else ""
    if name == "len":
        return len(text)
    if name == "split":
        return text.split(str(args[1])) if len(args) > 1 else text.split()
    if name == "join":
        return str(args[1]).join(str(item) for item in args[0]) if len(args) > 1 else text
    if name == "trim":
        return text.strip()
    if name == "lower":
        return text.lower()
    if name == "upper":
        return text.upper()
    if name == "replace":
        return text.replace(str(args[1]), str(args[2])) if len(args) > 2 else text
    if name == "contains":
        return str(args[1]) in text if len(args) > 1 else False
    if name == "starts_with":
        return text.startswith(str(args[1])) if len(args) > 1 else False
    if name == "ends_with":
        return text.endswith(str(args[1])) if len(args) > 1 else False
    if name == "format":
        return text.format(*args[1:])
    raise CmError("CM-E504", f"unknown str builtin: {name}")


def call_math(name: str, args: list[Any]) -> Any:
    """Dispatch one math builtin."""
    if name == "min":
        return min(args)
    if name == "max":
        return max(args)
    if name == "abs":
        return abs(args[0])
    if name == "round":
        return round(args[0], int(args[1]) if len(args) > 1 else 0)
    if name == "floor":
        return math.floor(args[0])
    if name == "ceil":
        return math.ceil(args[0])
    if name == "clamp":
        return min(max(args[0], args[1]), args[2])
    raise CmError("CM-E504", f"unknown math builtin: {name}")


def call_global(name: str, args: list[Any]) -> Any:
    """Dispatch one global helper."""
    if name == "or_else":
        return args[0] if args and args[0] is not None else (args[1] if len(args) > 1 else None)
    if name == "len":
        return len(args[0])
    if name == "str":
        return str(args[0])
    if name == "int":
        return int(args[0])
    if name == "float":
        return float(args[0])
    if name == "bool":
        return bool(args[0])
    if name == "min":
        return min(args)
    if name == "max":
        return max(args)
    if name == "abs":
        return abs(args[0])
    if name == "round":
        return round(args[0], int(args[1]) if len(args) > 1 else 0)
    if name == "floor":
        return math.floor(args[0])
    if name == "ceil":
        return math.ceil(args[0])
    raise CmError("CM-E504", f"unknown function: {name}")
