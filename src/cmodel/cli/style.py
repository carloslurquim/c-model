"""Shared terminal styling for CLI output."""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import contextmanager
from typing import Any

from rich.console import Console, Group
from rich.live import Live
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeElapsedColumn
from rich.spinner import Spinner
from rich.text import Text

_SPINNER_DELAY_S = 0.2
_PROGRESS_INTERVAL_S = 0.1
_STREAM_INTERVAL_MS = 33
_OPTIONS: dict[str, bool] = {}

__all__ = [
    "ACCENT",
    "SECONDARY",
    "OK",
    "WARN",
    "ERROR",
    "DIM",
    "Text",
    "console",
    "ok",
    "warn",
    "error",
    "info",
    "dim",
    "accent",
    "metric_color",
    "print_error",
    "print_ok",
    "print_info",
    "print_warn",
    "spinner",
    "progress",
    "stream_tokens",
    "humanize_bytes",
    "plain_table",
]

ACCENT = "#2563EB"
SECONDARY = "#60A5FA"
NEON = "#38BDF8"
MUTED = "#93C5FD"
OK = "green"
WARN = "yellow"
ERROR = "red"
DIM = "dim"


def console(*, stderr: bool = False) -> Console:
    """Return a console configured for the active stream."""
    stream = sys.stderr if stderr else sys.stdout
    isatty = stream.isatty()
    no_color = (
        bool(os.environ.get("NO_COLOR"))
        or os.environ.get("TERM") == "dumb"
        or _OPTIONS.get("no_color", False)
        or _OPTIONS.get("plain", False)
        or not isatty
    )
    return Console(
        file=stream,
        force_terminal=isatty and not no_color,
        no_color=no_color,
        highlight=False,
    )


def configure(args: object) -> None:
    """Apply global output flags for the current process."""
    _OPTIONS.clear()
    _OPTIONS.update(
        {
            "no_color": bool(getattr(args, "no_color", False)),
            "plain": bool(getattr(args, "plain", False)),
            "quiet": bool(getattr(args, "quiet", False)),
            "verbose": bool(getattr(args, "verbose", False)),
            "debug": bool(getattr(args, "debug", False)),
        }
    )


def quiet() -> bool:
    """Return True when nonessential output is suppressed."""
    return _OPTIONS.get("quiet", False)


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
    return Text(str(value), style=MUTED)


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
    if not quiet():
        console().print(ok(f"[OK] {message}"))


def print_info(message: object) -> None:
    """Print one secondary line to stdout."""
    if not quiet():
        console().print(info(f"[INFO] {message}"))


def print_warn(message: object) -> None:
    """Print one warning line to stdout."""
    if not quiet():
        console().print(warn(f"[WARN] {message}"))


def animation_enabled() -> bool:
    """Return True when terminal animation is allowed."""
    return bool(
        console().is_terminal
        and not os.environ.get("NO_COLOR")
        and not os.environ.get("CML_REDUCED_MOTION")
    )


@contextmanager
def spinner[Result](label: str, func: Callable[[], Result]) -> Any:
    """Run func, showing a delayed spinner only on an eligible terminal."""
    if not animation_enabled():
        yield func()
        return
    done = threading.Event()
    result: list[Result] = []
    failure: list[BaseException] = []

    def target() -> None:
        try:
            result.append(func())
        except BaseException as exc:
            failure.append(exc)
        finally:
            done.set()

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    if done.wait(_SPINNER_DELAY_S):
        if failure:
            raise failure[0]
        yield result[0]
        return
    view = Group(Spinner("line", style=ACCENT), Text(label, style=DIM))
    with Live(view, console=console(), refresh_per_second=10, transient=True):
        while not done.wait(_PROGRESS_INTERVAL_S):
            pass
    if failure:
        raise failure[0]
    yield result[0]


class _ProgressHandle:
    """Collect determinate progress updates with a render budget."""

    def __init__(self, label: str, total: float, *, animate: bool, total_bytes: bool) -> None:
        self.label = label
        self.total = total
        self.animate = animate
        self.total_bytes = total_bytes
        self.completed = 0.0
        self.rendered = 0
        self.started = time.monotonic()
        self._last_render = 0.0
        self._bar: Any = None
        self._task: Any = None

    def attach(self, bar: Any, task: Any) -> None:
        """Attach the Rich progress renderer."""
        self._bar = bar
        self._task = task

    def update(self, completed: float) -> None:
        """Coalesce one progress update to at most 10 per second."""
        self.completed = max(self.completed, float(completed))
        now = time.monotonic()
        if self._bar is None or now - self._last_render < _PROGRESS_INTERVAL_S:
            return
        self._last_render = now
        self.rendered += 1
        self._bar.update(self._task, completed=self.completed, refresh=True)

    def summary(self) -> str:
        """Return the final one-line summary."""
        elapsed = time.monotonic() - self.started
        amount = humanize_bytes(self.completed) if self.total_bytes else f"{self.completed:.0f}"
        return f"{self.label}: {amount} in {elapsed:.1f}s"


def humanize_bytes(value: int | float) -> str:
    """Format a byte count using decimal units."""
    amount = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1000 or unit == "TB":
            return f"{amount:.1f} {unit}" if unit != "B" else f"{amount:.0f} B"
        amount /= 1000
    return f"{amount:.1f} TB"


def plain_table(headers: list[str], rows: list[list[str]]) -> str:
    """Return a plain table with widths computed across all rows."""
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    lines = ["  ".join(header.ljust(widths[i]) for i, header in enumerate(headers))]
    lines.extend("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) for row in rows)
    return "\n".join(lines)


@contextmanager
def progress(label: str, total: float, *, total_bytes: bool = False) -> Any:
    """Report determinate progress at most 10 times per second."""
    handle = _ProgressHandle(label, total, animate=animation_enabled(), total_bytes=total_bytes)
    if not handle.animate:
        yield handle
        console().print(style_ok(handle.summary()))
        return
    columns = (
        TextColumn("{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
    )
    with Progress(*columns, console=console(), refresh_per_second=10) as bar:
        task = bar.add_task(label, total=total)
        handle.attach(bar, task)
        yield handle
    console().print(style_ok(handle.summary()))


def style_ok(value: object) -> Text:
    """Return success text without importing command modules."""
    return ok(value)


async def stream_tokens(
    stream: AsyncIterator[Any],
    on_token: Callable[[str], Any],
    metrics: Any = None,
) -> tuple[str, Any]:
    """Coalesce a token stream, invoke on_token, and return text and metrics."""
    from cmodel._llm.streaming import StreamMetrics, coalesce

    tracker = metrics or StreamMetrics()
    tracker.start()
    parts: list[str] = []

    async def observed() -> AsyncIterator[Any]:
        async for chunk in stream:
            tracker.observe(chunk)
            yield chunk

    async for chunk in coalesce(observed(), _STREAM_INTERVAL_MS):
        if not chunk.text:
            continue
        parts.append(chunk.text)
        callback = on_token(chunk.text)
        if asyncio.iscoroutine(callback):
            await callback
    return "".join(parts), tracker
