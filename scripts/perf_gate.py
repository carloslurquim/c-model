#!/usr/bin/env python3
"""Measure M0 startup budgets and M1 LLM overhead gates."""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cml.llm.stub.server import StubConfig, StubOllamaServer

BUDGETS_MS = {"--version": 30.0, "--help": 60.0}
SLACK = 1.2
REPEATS = 9
WARMUPS = 2
ROOT = Path(__file__).resolve().parent.parent
ASK_PREHTTP_BUDGET_MS = 350.0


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


def _isolated_env(tmp: Path, stub: StubOllamaServer) -> dict[str, str]:
    """Build an environment pointing at a running stub with isolated paths."""
    env = dict(os.environ)
    env.update(
        {
            "HOME": str(tmp),
            "XDG_CONFIG_HOME": str(tmp / "config"),
            "XDG_DATA_HOME": str(tmp / "data"),
            "XDG_CACHE_HOME": str(tmp / "cache"),
            "CML_OLLAMA_HOST": stub.host,
            "CML_CORE_TIMEOUT_S": "5",
        }
    )
    return env


def measure_ask_prehttp() -> tuple[float, float]:
    """Return median and first-run main-to-first-request time in milliseconds."""
    from cml.cli.parser import main

    stub = StubOllamaServer(StubConfig(chat_chunks=("x",)))
    stub.start_thread()
    samples: list[float] = []
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        config = tmp / "config" / "cml" / "cml.toml"
        env = _isolated_env(tmp, stub)
        keys = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "CML_OLLAMA_HOST")
        previous = {key: os.environ.get(key) for key in keys}
        try:
            for key in keys:
                os.environ[key] = env[key]
            for _ in range(REPEATS + WARMUPS):
                stub.request_times.clear()
                started = time.perf_counter()
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    main(["--config", str(config), "ask", "hi", "--no-stream", "--quiet"])
                if not stub.request_times:
                    raise RuntimeError("stub did not observe an HTTP request")
                samples.append((stub.request_times[0] - started) * 1000)
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            stub.stop_thread()
    return samples[0], statistics.median(samples[WARMUPS:])


def measure_first_token() -> float:
    """Return milliseconds from chat request receipt to first output byte."""
    stub = StubOllamaServer(StubConfig(chat_delay_ms=120, chat_chunks=("x",)))
    stub.start_thread()
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        config = tmp / "config" / "cml" / "cml.toml"
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "cml",
                "--config",
                str(config),
                "ask",
                "hi",
                "--stream",
                "--quiet",
            ],
            cwd=ROOT,
            env=_isolated_env(tmp, stub),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert process.stdout is not None
        deadline = time.time() + 5
        while "/api/chat" not in stub.request_paths and time.time() < deadline:
            time.sleep(0.005)
        chat_times = [wall for path, wall in stub.request_wall_by_path if path == "/api/chat"]
        if not chat_times:
            raise RuntimeError("stub did not observe a chat request")
        process.stdout.read(1)
        elapsed = (time.time() - chat_times[-1]) * 1000
        process.wait(timeout=5)
    stub.stop_thread()
    return elapsed


def measure_pull_rate() -> float:
    """Return observed pull progress updates per second."""
    stub = StubOllamaServer(StubConfig(pull_total=100, pull_steps=60))
    stub.start_thread()
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        config = tmp / "config" / "cml" / "cml.toml"
        started = time.perf_counter()
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "cml",
                "--config",
                str(config),
                "pull",
                "qwen3:1.7b",
            ],
            cwd=ROOT,
            env=_isolated_env(tmp, stub),
            capture_output=True,
            text=True,
            check=True,
        )
        elapsed = time.perf_counter() - started
    stub.stop_thread()
    updates = len([line for line in result.stdout.splitlines() if line.strip()])
    return updates / elapsed if elapsed else 0.0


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
    first_prehttp, median_prehttp = measure_ask_prehttp()
    prehttp_ok = median_prehttp <= ASK_PREHTTP_BUDGET_MS
    failures += not prehttp_ok
    first_token = measure_first_token()
    token_ok = first_token <= 500.0
    failures += not token_ok
    pull_rate = measure_pull_rate()
    pull_ok = pull_rate <= 30.5
    failures += not pull_ok
    print("\nM1 gates")
    print(
        f"{'ask pre-HTTP ms':<20} {ASK_PREHTTP_BUDGET_MS:>10.1f} "
        f"{median_prehttp:>10.1f} {'PASS' if prehttp_ok else 'FAIL'}"
    )
    print(f"  first uncached run: {first_prehttp:.1f} ms")
    print(
        f"{'first token ms':<20} {500.0:>10.1f} {first_token:>10.1f} "
        f"{'PASS' if token_ok else 'FAIL'}"
    )
    print(
        f"{'pull updates/s':<20} {30.0:>10.1f} {pull_rate:>10.1f} {'PASS' if pull_ok else 'FAIL'}"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
