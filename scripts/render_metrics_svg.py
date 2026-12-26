#!/usr/bin/env python3
"""Render build metrics as a privacy-safe blue SVG chart."""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/metrics-latest.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    metrics = data["metrics"]
    rows = [(key, value) for key, value in metrics.items() if key.endswith("_ms")]
    rows.extend(
        (key, value / 1_000_000) for key, value in metrics.items() if key.endswith("_bytes")
    )
    maximum = max(value for _, value in rows)
    bars = []
    for index, (name, value) in enumerate(rows):
        y = 90 + index * 28
        width = 480 * value / maximum
        label = html.escape(name.removesuffix("_ms").removesuffix("_bytes").replace("_", " "))
        unit = " MB" if name.endswith("_bytes") else " ms"
        bars.append(
            f'<text x="20" y="{y + 13}" fill="#60A5FA">{label}</text>'
            f'<rect x="250" y="{y}" width="{width:.1f}" height="18" rx="3" fill="#2563EB"/>'
            f'<text x="740" y="{y + 13}" fill="#38BDF8">{value:.1f}{unit}</text>'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{110 + len(rows) * 28}" '
        'viewBox="0 0 820 '
        f'{110 + len(rows) * 28}" role="img" aria-label="C-Model build metrics">'
        '<rect width="100%" height="100%" fill="#08111F"/>'
        '<text x="20" y="35" fill="#38BDF8" font-family="system-ui,sans-serif" font-size="18">'
        "C-Model build metrics - Linux synthetic reference profile</text>"
        '<text x="20" y="60" fill="#93C5FD" font-family="system-ui,sans-serif">'
        f"v{data['version']} · {data['git_sha']}</text>"
        '<g font-family="ui-monospace,monospace" font-size="11">' + "".join(bars) + "</g></svg>\n"
    )
    output = ROOT / f"dist/metrics-{data['version']}-{data['git_sha']}.svg"
    output.write_text(svg, encoding="utf-8")
    (ROOT / "dist/metrics-latest.svg").write_text(svg, encoding="utf-8")
    (ROOT / "docs/perf/charts/build-metrics.svg").write_text(svg, encoding="utf-8")
    print(output.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
