"""Compact welcome screen for a bare `cml` invocation."""

from __future__ import annotations

import sys

from ... import __version__
from .. import style
from ..banner import print_banner

_COMMANDS = (
    ("cml --version", "print the installed version"),
    ("cml --help", "list commands and options"),
    ("cml status", "show CPU, RAM, and disk usage"),
    ("cml doctor", "show environment diagnostics"),
    ("cml config path", "print the config file path"),
    ("cml config show", "print the effective configuration"),
)


def run(args: object) -> int:
    """Print the welcome summary without starting a terminal UI."""
    del args
    tty = sys.stdout.isatty()
    version = f"cml {__version__} (C-Model) - MIT - Carlos Lurqui"
    if tty:
        print_banner()
        style.print_heading(version)
    else:
        sys.stdout.write(version + "\n")
    for command, description in _COMMANDS:
        line = f"  {command:<18} {description}"
        if tty:
            style.print_info(line)
        else:
            sys.stdout.write(line + "\n")
    hint = "try: cml ask ... or cml --help"
    if tty:
        style.console().print(style.dim(hint))
    else:
        sys.stdout.write(hint + "\n")
    return 0
