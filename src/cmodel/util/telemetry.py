"""Shared host telemetry for `cml status` and `cml doctor`."""

from __future__ import annotations

from typing import Any


def system_metrics() -> dict[str, Any]:
    """Return CPU, RAM, and disk percentages from the host."""
    import psutil  # type: ignore[import-untyped]  # psutil ships no typing stubs

    return {
        "cpu": float(psutil.cpu_percent(interval=0.3)),
        "ram": int(round(float(psutil.virtual_memory().percent))),
        "disk": int(round(float(psutil.disk_usage(".").percent))),
    }


def format_status(metrics: dict[str, Any] | None = None) -> str:
    """Format the stable three-line status output."""
    values = system_metrics() if metrics is None else metrics
    return (
        f"cpu: {float(values['cpu']):.1f}%\n"
        f"ram: {int(values['ram'])}%\n"
        f"disk: {int(values['disk'])}%"
    )
