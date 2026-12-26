"""Shared host telemetry for `cml status` and `cml doctor`."""

from __future__ import annotations

from .. import sys as csys


def system_metrics() -> dict[str, float | int | None]:
    """Return CPU, RAM, and disk percentages from the host."""
    import psutil  # type: ignore[import-untyped]  # psutil ships no typing stubs

    try:
        disk: int | None = int(round(float(psutil.disk_usage(".").percent)))
    except OSError:
        disk = None
    return {
        "cpu": csys.cpu_percent(interval_s=0.3),
        "ram": _round_percent(csys.memory_percent()),
        "disk": disk,
    }


def _round_percent(value: float | int | None) -> int | None:
    """Round a percentage to the stable integer format."""
    return None if value is None else int(round(float(value)))


def _format_percent(key: str, value: float | int | None) -> str:
    """Format one metric, preserving n/a for unreadable counters."""
    if value is None:
        return f"{key}: n/a"
    rendered = f"{float(value):.1f}%" if key == "cpu" else f"{int(value)}%"
    return f"{key}: {rendered}"


def format_status(metrics: dict[str, float | int | None] | None = None) -> str:
    """Format the stable three-line status output."""
    values = system_metrics() if metrics is None else metrics
    return "\n".join(_format_percent(key, values[key]) for key in ("cpu", "ram", "disk"))
