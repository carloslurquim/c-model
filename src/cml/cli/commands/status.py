"""Command implementation for `cml status`."""

from __future__ import annotations

from argparse import Namespace

from ...util.telemetry import format_status


def run(args: Namespace) -> int:
    """Print host CPU, RAM, and disk usage."""
    del args
    print(format_status())
    return 0
