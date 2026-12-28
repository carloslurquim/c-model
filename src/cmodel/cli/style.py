"""Shared terminal output for C-Model CLI commands."""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from rich.console import Console
    from rich.text import Text

_SPINNER_DELAY_S = 0.2
_PROGRESS_INTERVAL_S = 0.1
_STREAM_INTERVAL_MS = 33
_OPTIONS: dict[str, bool] = {}

PRIMARY = "#2563EB"
SECONDARY = "#60A5FA"
HIGHLIGHT = "#38BDF8"
MUTED = "#93C5FD"
OK = "green"
WARN = "yellow"
ERROR = "red"
DIM = "dim"

ACCENT = PRIMARY
NEON = HIGHLIGHT

__all__ = [
    "ACCENT",
    "SECONDARY",
    "NEON",
    "MUTED",
    "OK",
    "WARN",
    "ERROR",
    "DIM",
    "configure",
    "quiet",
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
    "print_heading",
    "print_kv",
    "print_table",
    "spinner",
    "progress",
    "stream_tokens",
    "humanize_bytes",
    "plain_table",
]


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
            "json": bool(getattr(args, "json", False)),
        }
    )


def quiet() -> bool:
    """Return True when nonessential output is suppressed."""
    return _OPTIONS.get("quiet", False)


def _flag(name: str) -> bool:
    return _OPTIONS.get(name, False)


def _stream(stderr: bool = False) -> Any:
    return sys.stderr if stderr else sys.stdout


def color_enabled(*, stderr: bool = False) -> bool:
    """Return True when semantic colors are usable on the selected stream."""
    return bool(
        _stream(stderr).isatty()
        and not os.environ.get("NO_COLOR")
        and os.environ.get("TERM") != "dumb"
        and not _flag("no_color")
        and not _flag("plain")
    )


def unicode_enabled(*, stderr: bool = False) -> bool:
    """Return True when the selected stream can render UTF-8 symbols."""
    encoding = (getattr(_stream(stderr), "encoding", "") or "").lower()
    encoding = encoding.replace("-", "").replace("_", "")
    return os.environ.get("CML_ASCII") != "1" and encoding in {"utf8", "utf8mb4"}


def console(*, stderr: bool = False) -> Console:
    """Return a console configured for the active stream."""
    from rich.console import Console

    enabled = color_enabled(stderr=stderr)
    return Console(
        file=_stream(stderr),
        force_terminal=enabled,
        no_color=not enabled,
        highlight=False,
    )


def _symbol(kind: str, *, stderr: bool = False) -> str:
    if not unicode_enabled(stderr=stderr):
        return {"success": "ok:", "warn": "warning:"}.get(kind, "")
    return {"success": "\u2713", "warn": "!"}.get(kind, "")


def _line(message: object, style_name: str, *, stderr: bool = False, prefix: str = "") -> None:
    body = str(message)
    text = f"{prefix} {body}" if prefix else body
    if color_enabled(stderr=stderr):
        console(stderr=stderr).print(text, style=style_name)
    else:
        _stream(stderr).write(text + "\n")


def _text(value: object, style_name: str) -> Text:
    from rich.text import Text

    return Text(str(value), style=style_name)


def ok(value: object) -> Text:
    """Return success text."""
    return _text(value, OK)


def warn(value: object) -> Text:
    """Return warning text."""
    return _text(value, WARN)


def error(value: object) -> Text:
    """Return error text."""
    return _text(value, ERROR)


def info(value: object) -> Text:
    """Return secondary information text."""
    return _text(value, SECONDARY)


def dim(value: object) -> Text:
    """Return muted text."""
    return _text(value, MUTED)


def accent(value: object) -> Text:
    """Return accent text."""
    return _text(value, ACCENT)


def metric_color(value: float) -> str:
    """Return the semantic style for a percentage."""
    if value >= 90:
        return ERROR
    if value >= 70:
        return WARN
    return OK


def print_error(code: str, message: object) -> None:
    """Print one typed error line to stderr."""
    _line(f"error[{code}]: {message}", ERROR, stderr=True)


def print_ok(message: object) -> None:
    """Print one success line to stdout."""
    if not quiet():
        _line(message, OK, prefix=_symbol("success"))


def print_info(message: object) -> None:
    """Print one secondary line to stdout."""
    if not quiet():
        _line(message, SECONDARY)


def print_warn(message: object) -> None:
    """Print one warning line to stderr."""
    if not quiet():
        _line(message, WARN, stderr=True, prefix=_symbol("warn", stderr=True))


def print_heading(message: object, *, stderr: bool = False) -> None:
    """Print one section heading."""
    if not quiet():
        _line(message, PRIMARY, stderr=stderr)


def print_kv(
    pairs: Sequence[tuple[str, object]],
    *,
    styles: Mapping[str, str] | None = None,
    stderr: bool = False,
) -> None:
    """Print aligned key-value information."""
    width = max((len(key) for key, _ in pairs), default=0) + 2
    for key, value in pairs:
        text = f"{key + ':':<{width}}{value}"
        style_name = (styles or {}).get(key, SECONDARY)
        if color_enabled(stderr=stderr):
            console(stderr=stderr).print(text, style=style_name)
        else:
            _stream(stderr).write(text + "\n")


def plain_table(headers: list[str], rows: list[list[str]]) -> str:
    """Return a plain table with widths computed across all rows."""
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    lines = ["  ".join(header.ljust(widths[i]) for i, header in enumerate(headers))]
    lines.extend("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) for row in rows)
    return "\n".join(lines)


def print_table(headers: list[str], rows: list[list[str]], *, stderr: bool = False) -> None:
    """Print a compact table, using Rich only on a styled terminal."""
    if color_enabled(stderr=stderr):
        from rich.table import Table

        table = Table(box=None, show_edge=False, pad_edge=False, padding=(0, 1))
        for header in headers:
            table.add_column(header, style=SECONDARY, header_style=PRIMARY)
        for row in rows:
            table.add_row(*row)
        console(stderr=stderr).print(table)
        return
    _stream(stderr).write(plain_table(headers, rows) + "\n")


def animation_enabled() -> bool:
    """Return True when terminal animation is allowed."""
    return bool(
        console(stderr=True).is_terminal
        and color_enabled(stderr=True)
        and not os.environ.get("CML_REDUCED_MOTION")
        and not quiet()
        and not _flag("json")
    )


@contextmanager
def spinner[Result](label: str, func: Callable[[], Result]) -> Iterator[Result]:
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
    from rich.console import Group
    from rich.live import Live
    from rich.spinner import Spinner

    view = Group(Spinner("line", style=ACCENT), _text(label, DIM))
    try:
        with Live(view, console=console(stderr=True), refresh_per_second=10, transient=True):
            while not done.wait(_PROGRESS_INTERVAL_S):
                pass
        if failure:
            raise failure[0]
        yield result[0]
    finally:
        worker.join(timeout=_PROGRESS_INTERVAL_S)


class _ProgressHandle:
    """Collect real progress updates with a render budget."""

    def __init__(
        self, label: str, total: float | None, *, animate: bool, total_bytes: bool
    ) -> None:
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

    def update(self, completed: float, total: float | None = None) -> None:
        """Coalesce one progress update to at most 10 per second."""
        if total is not None and total != self.total:
            self.total = total
            if self._bar is not None:
                self._bar.update(self._task, total=total, refresh=False)
        self.completed = max(self.completed, float(completed))
        now = time.monotonic()
        if self._bar is None or now - self._last_render < _PROGRESS_INTERVAL_S:
            return
        self._last_render = now
        self.rendered += 1
        self._bar.update(self._task, completed=self.completed, refresh=True)

    def summary(self) -> str:
        """Return the final one-line summary without invented percentages."""
        elapsed = time.monotonic() - self.started
        amount = humanize_bytes(self.completed) if self.total_bytes else f"{self.completed:.0f}"
        if self.total:
            return f"{self.label}: {amount} ({self.completed / self.total:.0%}) in {elapsed:.1f}s"
        return f"{self.label}: {amount} in {elapsed:.1f}s"


def humanize_bytes(value: int | float) -> str:
    """Format a byte count using decimal units."""
    amount = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1000 or unit == "TB":
            return f"{amount:.1f} {unit}" if unit != "B" else f"{amount:.0f} B"
        amount /= 1000
    return f"{amount:.1f} TB"


@contextmanager
def progress(
    label: str, total: float | None = None, *, total_bytes: bool = False
) -> Iterator[_ProgressHandle]:
    """Report real determinate progress at most 10 times per second."""
    handle = _ProgressHandle(label, total, animate=animation_enabled(), total_bytes=total_bytes)
    try:
        if not handle.animate:
            yield handle
            return
        from rich.progress import (
            BarColumn,
            Progress,
            TaskProgressColumn,
            TextColumn,
            TimeElapsedColumn,
        )

        columns = (
            TextColumn("{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeElapsedColumn(),
        )
        with Progress(*columns, console=console(stderr=True), refresh_per_second=10) as bar:
            task = bar.add_task(label, total=total)
            handle.attach(bar, task)
            yield handle
    finally:
        if not quiet() and not _flag("json"):
            _line(
                handle.summary(),
                OK,
                stderr=True,
                prefix=_symbol("success", stderr=True),
            )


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
