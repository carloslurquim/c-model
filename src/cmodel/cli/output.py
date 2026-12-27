"""Stable machine-readable CLI output."""

from __future__ import annotations

import json
import sys
from typing import Any


def emit_json(
    command: str,
    *,
    data: Any = None,
    error: dict[str, str] | None = None,
    metrics: dict[str, Any] | None = None,
) -> None:
    """Print one structured JSON envelope with no decoration."""
    payload = {
        "ok": error is None,
        "command": command,
        "data": {} if data is None else data,
        "error": error,
        "metrics": {} if metrics is None else metrics,
    }
    sys.stdout.write(json.dumps(payload, separators=(",", ":"), default=str) + "\n")


def json_error(code: str, message: str, *, note: str | None = None) -> dict[str, str]:
    """Build a structured CLI error."""
    error = {"code": code, "message": message}
    if note:
        error["note"] = note
    return error
