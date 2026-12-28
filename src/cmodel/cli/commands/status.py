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
    pairs: list[tuple[str, str]] = []
    styles: dict[str, str] = {}
    for line in lines:
        key, raw = line.split(": ", 1)
        pairs.append((key, raw))
        styles[key] = style.DIM if raw == "n/a" else style.metric_color(float(raw.rstrip("%")))
    style.print_kv(pairs, styles=styles)
    return 0
