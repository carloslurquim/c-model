"""Time builtins."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from ...errors import CmError
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one time builtin."""
    if name == "now_unix":
        return int(time.time())
    if name == "now_iso":
        return datetime.now(UTC).isoformat()
    if name == "sleep_ms":
        duration = int(args[0]) / 1000
        if duration < 0 or duration > 60:
            raise CmError("CM-E602", "sleep_ms exceeds 60 seconds")
        time.sleep(duration)
        return True
    raise CmError("CM-E504", f"unknown time builtin: {name}")
