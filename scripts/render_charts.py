#!/usr/bin/env python3
"""Render flat SVG charts from docs/perf/data.json."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "perf" / "data.json"
CHARTS = ROOT / "docs" / "perf" / "charts"
ACCENT = "#2563EB"
SECONDARY = "#60A5FA"
MUTED = "#93C5FD"


def bar_chart(path: Path, title: str, rows: list[tuple[str, float, float, str]]) -> None:
    """Write a horizontal bar chart with direct labels."""
    width = 720
    row_height = 30
    height = 44 + row_height * len(rows)
    maximum = max(limit for _, _, limit, _ in rows) or 1.0
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(title)}">',
        '<rect width="100%" height="100%" fill="#08111F"/>',
        '<text x="16" y="24" font-family="system-ui" font-size="13" fill="#38BDF8">'
        f"{escape(title)}</text>",
    ]
    for index, (label, actual, limit, color) in enumerate(rows):
        y = 40 + index * row_height
        bar_width = max(1.0, actual / maximum * 420)
        parts.append(
            f'<text x="16" y="{y + 13}" font-family="system-ui" font-size="11" '
            f'fill="#D9DBDF">{escape(label)}</text>'
        )
        parts.append(
            f'<rect x="210" y="{y + 3}" width="{bar_width:.1f}" height="16" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{210 + bar_width + 6:.1f}" y="{y + 15}" font-family="system-ui" '
            f'font-size="11" fill="#93C5FD">{actual:.1f} / {limit:.1f}</text>'
        )
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def stacked_chart(path: Path, title: str, groups: dict[str, float]) -> None:
    """Write one stacked bar for bundle composition."""
    total = sum(groups.values()) or 1.0
    colors = [ACCENT, "#38BDF8", SECONDARY, MUTED, "#1E3A5F"]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="200" '
        'viewBox="0 0 720 200" role="img" aria-label="Bundle composition">',
        '<rect width="100%" height="100%" fill="#08111F"/>',
        '<text x="16" y="24" font-family="system-ui" font-size="13" fill="#38BDF8">'
        f"{escape(title)}</text>",
    ]
    x = 16.0
    for (name, value), color in zip(groups.items(), colors, strict=False):
        width = value / total * 688
        parts.append(f'<rect x="{x:.1f}" y="44" width="{width:.1f}" height="28" fill="{color}"/>')
        legend_y = 96 + list(groups).index(name) * 20
        parts.append(
            f'<rect x="16" y="{legend_y - 10}" width="10" height="10" fill="{color}"/>'
            f'<text x="34" y="{legend_y}" font-family="system-ui" font-size="11" fill="#D9DBDF">'
            f"{escape(name)}: {value:.1f} MB</text>"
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
        ("--version bundle", None, "--version bundle"),
        ("--help source", "--help source", None),
        ("status bundle", None, "status bundle"),
        ("ask pre-HTTP source", "ask pre-HTTP source", None),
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
