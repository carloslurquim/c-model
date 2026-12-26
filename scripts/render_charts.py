#!/usr/bin/env python3
"""Render flat SVG charts from docs/perf/data.json."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "perf" / "data.json"
CHARTS = ROOT / "docs" / "perf" / "charts"
ACCENT = "#2DD4BF"
SECONDARY = "#60A5FA"
MUTED = "#94A3B8"


def bar_chart(path: Path, title: str, rows: list[tuple[str, float, float, str]]) -> None:
    """Write a horizontal bar chart with direct labels."""
    width = 720
    row_height = 30
    height = 44 + row_height * len(rows)
    maximum = max(limit for _, _, limit, _ in rows) or 1.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fff"/>',
        f'<text x="16" y="24" font-family="system-ui" font-size="13" fill="#000">{title}</text>',
    ]
    for index, (label, actual, limit, color) in enumerate(rows):
        y = 40 + index * row_height
        bar_width = max(1.0, actual / maximum * 420)
        parts.append(
            f'<text x="16" y="{y + 13}" font-family="system-ui" font-size="11" '
            f'fill="#000">{label}</text>'
        )
        parts.append(
            f'<rect x="210" y="{y + 3}" width="{bar_width:.1f}" height="16" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{210 + bar_width + 6:.1f}" y="{y + 15}" font-family="system-ui" '
            f'font-size="11" fill="#000">{actual:.1f} / {limit:.1f}</text>'
        )
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def stacked_chart(path: Path, title: str, groups: dict[str, float]) -> None:
    """Write one stacked bar for bundle composition."""
    total = sum(groups.values()) or 1.0
    colors = [ACCENT, SECONDARY, MUTED, "#334155", "#E2E8F0"]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="180" viewBox="0 0 720 180">',
        '<rect width="100%" height="100%" fill="#fff"/>',
        f'<text x="16" y="24" font-family="system-ui" font-size="13" fill="#000">{title}</text>',
    ]
    x = 16.0
    for (name, value), color in zip(groups.items(), colors, strict=False):
        width = value / total * 688
        parts.append(f'<rect x="{x:.1f}" y="44" width="{width:.1f}" height="28" fill="{color}"/>')
        parts.append(
            f'<text x="{x:.1f}" y="88" font-family="system-ui" font-size="11" fill="#000">'
            f'{name}: {value:.1f} MB</text>'
        )
        x += width
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main() -> int:
    """Render all charts from the measured JSON data."""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    gates = {row["name"]: row for row in data["gates"]}
    CHARTS.mkdir(parents=True, exist_ok=True)

    startup_rows = []
    for label, source_key, bundle_key in (
        ("--version source", "--version source", "--version bundle"),
        ("--version bundle", "--version source", "--version bundle"),
        ("--help source", "--help source", None),
        ("status bundle", None, "status bundle"),
        ("ask pre-HTTP source", "ask pre-HTTP source", None),
        ("TUI frame source", "TUI frame", None),
    ):
        key = source_key or bundle_key
        if key and key in gates:
            row = gates[key]
            color = ACCENT if source_key else SECONDARY
            startup_rows.append((label, row["actual"], row["limit"], color))
    bar_chart(CHARTS / "startup.svg", "Startup probes: actual vs limit (ms)", startup_rows)

    gate_rows = [
        (row["name"], row["actual"], row["limit"], ACCENT if row["pass"] else MUTED)
        for row in data["gates"]
    ]
    bar_chart(CHARTS / "gates.svg", "All gates: actual vs limit", gate_rows)
    stacked_chart(CHARTS / "bundle.svg", "Bundle composition (MB)", data["bundle_composition_mb"])
    print("rendered 3 charts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
