"""Shared terminal styling for CLI output."""

from __future__ import annotations

import os
import sys

from rich.console import Console
from rich.text import Text

__all__ = [
    "ACCENT", "SECONDARY", "OK", "WARN", "ERROR", "DIM", "Text", "console",
    "ok", "warn", "error", "info", "dim", "accent", "metric_color",
    "print_error", "print_ok", "print_info", "print_warn",
]

ACCENT = "cyan"
SECONDARY = "blue"
OK = "green"
WARN = "yellow"
ERROR = "red"
DIM = "dim"


def console(*, stderr: bool = False) -> Console:
    """Return a console configured for the active stream."""
    stream = sys.stderr if stderr else sys.stdout
    isatty = stream.isatty()
    no_color = bool(os.environ.get("NO_COLOR")) or not isatty
    return Console(
        file=stream,
        force_terminal=isatty and not no_color,
        no_color=no_color,
        highlight=False,
    )


def ok(value: object) -> Text:
    """Return success text."""
    return Text(str(value), style=OK)


def warn(value: object) -> Text:
    """Return warning text."""
    return Text(str(value), style=WARN)


def error(value: object) -> Text:
    """Return error text."""
    return Text(str(value), style=ERROR)


def info(value: object) -> Text:
    """Return secondary information text."""
    return Text(str(value), style=SECONDARY)


def dim(value: object) -> Text:
    """Return muted text."""
    return Text(str(value), style=DIM)


def accent(value: object) -> Text:
    """Return accent text."""
    return Text(str(value), style=ACCENT)


def metric_color(value: float) -> str:
    """Return the semantic style for a percentage."""
    if value >= 90:
        return ERROR
    if value >= 70:
        return WARN
    return OK


def print_error(code: str, message: object) -> None:
    """Print one typed error line to stderr."""
    console(stderr=True).print(error(f"error[{code}]: {message}"))


def print_ok(message: object) -> None:
    """Print one success line to stdout."""
    console().print(ok(message))


def print_info(message: object) -> None:
    """Print one secondary line to stdout."""
    console().print(info(message))


def print_warn(message: object) -> None:
    """Print one warning line to stdout."""
    console().print(warn(message))
