#!/usr/bin/env python3
"""Measure M0 startup budgets for the cml fast path."""

from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

BUDGETS_MS = {"--version": 30.0, "--help": 60.0}
SLACK = 1.2
REPEATS = 9
WARMUPS = 2
ROOT = Path(__file__).resolve().parent.parent


def environment() -> dict[str, str]:
    """Return a child environment that imports the source tree."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return env


def command(flag: str) -> list[str]:
    """Build the command used for one fast-path measurement."""
    return [sys.executable, "-m", "cml", flag]


def measure(flag: str) -> float:
    """Return the median wall time in milliseconds for one command."""
    env = environment()
    for _ in range(WARMUPS):
        subprocess.run(command(flag), env=env, stdout=subprocess.DEVNULL, check=True)
    samples: list[float] = []
    for _ in range(REPEATS):
        started = time.perf_counter_ns()
        subprocess.run(command(flag), env=env, stdout=subprocess.DEVNULL, check=True)
        samples.append((time.perf_counter_ns() - started) / 1_000_000)
    return statistics.median(samples)


def import_costs(flag: str) -> list[tuple[int, str]]:
    """Return the largest self import costs from an -X importtime run."""
    cmd = [sys.executable, "-X", "importtime", "-m", "cml", flag]
    result = subprocess.run(cmd, env=environment(), capture_output=True, text=True)
    rows: list[tuple[int, str]] = []
    for line in result.stderr.splitlines():
        parts = line.split("|")
        if len(parts) < 3:
            continue
        try:
            self_us = int(parts[0].split()[-1])
        except IndexError, ValueError:
            continue
        rows.append((self_us, parts[2].strip()))
    return sorted(rows, reverse=True)[:5]


def main() -> int:
    """Print the budget table and fail when a median exceeds budget with slack."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--importtime", action="store_true", help="show top import costs")
    options = parser.parse_args()
    failures = 0
    print(f"{'command':<12} {'budget ms':>10} {'actual ms':>10} {'limit ms':>10} result")
    for flag, budget in BUDGETS_MS.items():
        actual = measure(flag)
        limit = budget * SLACK
        passed = actual <= limit
        failures += not passed
        print(
            f"{flag:<12} {budget:>10.1f} {actual:>10.1f} {limit:>10.1f} "
            f"{'PASS' if passed else 'FAIL'}"
        )
        if options.importtime:
            for cost, module in import_costs(flag):
                print(f"  import {cost:>7} us  {module}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
