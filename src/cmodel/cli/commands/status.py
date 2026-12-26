"""Command implementation for `cml status`."""

from __future__ import annotations

from argparse import Namespace

from ...util.telemetry import format_status
from .. import style


def run(args: Namespace) -> int:
    """Print host CPU, RAM, and disk usage."""
    del args
    lines = format_status().splitlines()
    for line in lines:
        key, raw = line.split(": ", 1)
        missing = raw == "n/a"
        value = 0.0 if missing else float(raw.rstrip("%"))
        text = f"{key}: {raw}"
        color = style.DIM if missing else style.metric_color(value)
        style.console().print(style.Text(text, style=color))
    return 0
