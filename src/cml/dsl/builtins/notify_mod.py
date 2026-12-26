"""Notification builtin with a ten-per-minute rate limit."""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import Any

from ...errors import CmError
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Send one notification, falling back to stderr."""
    if name != "send":
        raise CmError("CM-E504", f"unknown notify builtin: {name}")
    now = context.clock()
    context.notify_times[:] = [item for item in context.notify_times if now - item < 60]
    if len(context.notify_times) >= 10:
        raise CmError("CM-E604", "notify rate limit exceeded")
    context.notify_times.append(now)
    title = str(args[0])
    body = str(args[1])
    executable = shutil.which("notify-send")
    try:
        if executable:
            subprocess.run([executable, title, body], check=False, timeout=5)
        else:
            sys.stderr.write(f"{title}: {body}\n")
    except OSError:
        sys.stderr.write(f"{title}: {body}\n")
    return True
