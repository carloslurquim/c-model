#!/usr/bin/env python3
"""Estimate performance for user-supplied synthetic targets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def estimates(
    profile: dict[str, Any], metrics: dict[str, float], target: argparse.Namespace
) -> dict[str, float]:
    result: dict[str, float] = {}
    for name, base in metrics.items():
        if name.endswith("_bytes"):
            result[name] = base
        elif any(word in name for word in ("status", "config", "doctor")):
            result[name] = base * target.disk_factor / profile["disk_factor"]
        else:
            result[name] = (
                base
                * (profile["cores"] / target.cores)
                * (target.cpu_factor / profile["cpu_factor"])
                / target.memory_factor
            )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cores", type=float, default=8)
    parser.add_argument("--cpu-factor", type=float, default=1.0)
    parser.add_argument("--disk-factor", type=float, default=1.0)
    parser.add_argument("--memory-factor", type=float, default=1.0)
    parser.add_argument(
        "--profile", type=Path, default=ROOT / "docs/experimental/reference_profile.json"
    )
    parser.add_argument("--metrics", type=Path, default=ROOT / "dist/metrics-latest.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if min(args.cores, args.cpu_factor, args.disk_factor, args.memory_factor) <= 0:
        parser.error("factors and cores must be positive")
    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    metrics = json.loads(args.metrics.read_text(encoding="utf-8"))["metrics"]
    result = estimates(profile, metrics, args)
    if args.json:
        print(json.dumps({"caveat": "approximation, not benchmark", "estimates": result}, indent=2))
    else:
        print("approximation, not benchmark")
        for name, value in result.items():
            unit = "bytes" if name.endswith("_bytes") else "ms"
            print(f"~ {name}: {value:.1f} {unit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
