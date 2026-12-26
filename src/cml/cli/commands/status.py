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
        value = float(raw.rstrip("%"))
        text = f"{key}: {value:.1f}%" if key == "cpu" else f"{key}: {int(value)}%"
        style.console().print(style.Text(text, style=style.metric_color(value)))
    return 0
