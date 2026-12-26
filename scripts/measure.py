#!/usr/bin/env python3
"""Write measured perf data to docs/perf/data.json."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import perf_gate  # noqa: E402


def metric(name: str, budget: float, actual: float, *, higher_is_better: bool = False) -> dict:
    """Build one gate record with its 20 percent slack limit."""
    limit = budget * perf_gate.SLACK
    passed = actual >= limit if higher_is_better else actual <= limit
    return {
        "name": name,
        "budget": round(budget, 1),
        "actual": round(actual, 1),
        "limit": round(limit, 1),
        "higher_is_better": higher_is_better,
        "pass": passed,
    }


def bundle_composition() -> dict[str, float]:
    """Return bundle size by top-level component in decimal megabytes."""
    groups = {
        "libpython": 0.0,
        "libcrypto": 0.0,
        "pydantic_core": 0.0,
        "cml-bin": 0.0,
        "other": 0.0,
    }
    for path in (ROOT / "dist" / "cml").rglob("*"):
        if not path.is_file():
            continue
        name = path.name.lower()
        if name.startswith("libpython"):
            key = "libpython"
        elif name.startswith("libcrypto"):
            key = "libcrypto"
        elif "pydantic_core" in name:
            key = "pydantic_core"
        elif name == "cml-bin":
            key = "cml-bin"
        else:
            key = "other"
        groups[key] += path.stat().st_size / 1_000_000
    return {key: round(value, 1) for key, value in groups.items()}


def main() -> int:
    """Run the perf probes and write the JSON data file."""
    load1_before = perf_gate._loadavg()[0]
    metrics = [
        metric("--version source", 30.0, perf_gate.measure("--version")),
        metric("--help source", 60.0, perf_gate.measure("--help")),
    ]
    _, ask_ms = perf_gate.measure_ask_prehttp()
    metrics.append(metric("ask pre-HTTP source", 350.0, ask_ms))
    metrics.append(metric("first token source", 500.0, perf_gate.measure_first_token()))
    metrics.append(
        metric(
            "pull updates/s",
            30.0,
            perf_gate.measure_pull_rate(),
            higher_is_better=True,
        )
    )
    _, spawn_ms = perf_gate.measure_spawn()
    metrics.append(metric("spawn", 80.0, spawn_ms))
    metrics.append(metric("parse+check", 5.0, perf_gate.measure_parse()))
    metrics.append(metric("TUI frame", 400.0, perf_gate.measure_tui_first_frame()))
    metrics.append(
        metric(
            "--version bundle",
            30.0,
            perf_gate._bundle_command_ms(["./dist/cml/cml", "--version"]),
        )
    )
    metrics.append(
        metric(
            "status bundle",
            120.0,
            perf_gate._bundle_command_ms(["./dist/cml/cml", "status"]),
        )
    )
    metrics.append(
        metric("bundle dir MB", 50.0, perf_gate._dir_size_mb(ROOT / "dist" / "cml"))
    )
    metrics.append(
        metric(
            "bundle zip MB",
            20.0,
            perf_gate._zip_size_mb(ROOT / "dist" / "cml-linux-x86_64-0.1.3.zip"),
        )
    )
    condition = (
        "idle" if load1_before <= 0.25 * (os.cpu_count() or 1) else "loaded"
    )
    payload = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "reference-host": "linux-x86_64",
        "condition": condition,
        "generated_by": "scripts/measure.py",
        "schema_version": 1,
        "slack": perf_gate.SLACK,
        "gates": metrics,
        "bundle_composition_mb": bundle_composition(),
    }
    target = ROOT / "docs" / "perf" / "data.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)} ({len(metrics)} gates)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
