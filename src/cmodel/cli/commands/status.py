"""Command implementation for `cml status`."""

from __future__ import annotations

from argparse import Namespace

from ...util.telemetry import format_status
from .. import style
from ..output import emit_json


def run(args: Namespace) -> int:
    """Print host CPU, RAM, and disk usage."""
    lines = format_status().splitlines()
    if getattr(args, "json", False):
        data = {}
        for line in lines:
            key, raw = line.split(": ", 1)
            data[key] = None if raw == "n/a" else float(raw.rstrip("%"))
        emit_json("status", data=data)
        return 0
    for line in lines:
        key, raw = line.split(": ", 1)
        missing = raw == "n/a"
        value = 0.0 if missing else float(raw.rstrip("%"))
        text = f"{key}: {raw}"
        color = style.DIM if missing else style.metric_color(value)
        style.console().print(style.Text(text, style=color))
    return 0
