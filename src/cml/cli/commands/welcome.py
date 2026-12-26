"""Plain welcome screen for a bare `cml` invocation."""

from __future__ import annotations

import sys

from ... import __version__
from ...util.telemetry import system_metrics
from .. import style

_BANNER = r"""
     ██████     ███    ███  ██████  ██████  ███████ ██      
    ██          ████  ████ ██    ██ ██   ██ ██      ██      
    ██          ██ ████ ██ ██    ██ ██   ██ █████   ██      
    ██          ██  ██  ██ ██    ██ ██   ██ ██      ██      
     ██████     ██      ██  ██████  ██████  ███████ ███████
            ─────────────────────────────────────
            C      MODEL  | by      Carlos Lurqui
""".strip("\n")

_COMMANDS = (
    ("cml --version", "print the installed version"),
    ("cml --help", "list commands and options"),
    ("cml status", "show CPU, RAM, and disk usage"),
    ("cml doctor", "show environment diagnostics"),
    ("cml config path", "print the config file path"),
    ("cml config show", "print the effective configuration"),
)


def _status_line() -> str:
    """Return the compact CPU, RAM, and disk line."""
    metrics = system_metrics()
    return (
        f"status: cpu {float(metrics['cpu']):.1f}%  "
        f"ram {int(metrics['ram'])}%  disk {int(metrics['disk'])}%"
    )


def run(args: object) -> int:
    """Print the welcome summary without starting a terminal UI."""
    del args
    lines = [f"cml {__version__} (C-Model) - MIT - Carlos Lurqui", _status_line()]
    if sys.stdout.isatty():
        lines.insert(0, _BANNER)
    lines.extend(f"  {command:<18} {description}" for command, description in _COMMANDS)
    lines.append("try: cml ask ... or cml --help")
    console = style.console()
    if sys.stdout.isatty():
        console.print(style.accent("\n".join(lines[:6])))
        for line in lines[6:]:
            console.print(style.dim(line) if line.startswith("try:") else style.info(line))
    else:
        console.print("\n".join(lines))
    return 0
