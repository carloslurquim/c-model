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
SPAWN_BUDGET_MS = 80.0
PARSE_BUDGET_MS = 5.0
TUI_BUDGET_MS = 400.0
BUNDLE_VERSION_BUDGET_MS = 30.0
BUNDLE_STATUS_BUDGET_MS = 120.0
BUNDLE_DIR_BUDGET_MB = 50.0
BUNDLE_ZIP_BUDGET_MB = 20.0
ZIP_SLACK = 1.2


def _loadavg() -> tuple[float, float, float, int]:
    """Return 1/5/15-minute load averages and the CPU count."""
    values = Path("/proc/loadavg").read_text(encoding="utf-8").split()
    return float(values[0]), float(values[1]), float(values[2]), os.cpu_count() or 1


def _print_loadavg(label: str) -> float:
    """Print the host load and return the 1-minute average."""
    load1, load5, load15, cores = _loadavg()
    print(
        f"perf_gate: loadavg {label}: load1={load1:.2f} load5={load5:.2f} "
        f"load15={load15:.2f} cores={cores}"
    )
    return load1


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


def measure_spawn() -> tuple[float, float]:
    """Return first and median child spawn-to-Hello time in milliseconds."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "spawn_probe.py")],
        env=environment(),
        capture_output=True,
        text=True,
        check=True,
    )
    first, median = result.stdout.split()
    return float(first), float(median)


def measure_parse() -> float:
    """Return median parse-plus-typecheck time for a 200-line program."""
    from cml.dsl.parser import parse
    from cml.dsl.typesys import check
    from cml.sandbox.policy import CapabilitySet

    body = "\n".join(f"  let v{i}: int = {i} + 1" for i in range(196))
    source = f"@cap(store=true)\nflow main {{\n{body}\n}}\n"
    samples: list[float] = []
    for _ in range(REPEATS + WARMUPS):
        started = time.perf_counter()
        check(parse(source), CapabilitySet.from_mapping({"store": True}))
        samples.append((time.perf_counter() - started) * 1000)
    return statistics.median(samples[WARMUPS:])


def measure_tui_first_frame() -> float:
    """Return median wall time to a mounted Textual test app."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "tui_probe.py")],
        env=environment(),
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def _bundle_command_ms(cmd: list[str]) -> float:
    """Return median wall time for a built binary command."""
    for _ in range(WARMUPS):
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    samples: list[float] = []
    for _ in range(REPEATS):
        started = time.perf_counter_ns()
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        samples.append((time.perf_counter_ns() - started) / 1_000_000)
    return statistics.median(samples)


def _dir_size_mb(path: Path) -> float:
    """Return directory size in decimal megabytes."""
    total = sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
    return total / 1_000_000


def _zip_size_mb(path: Path) -> float:
    """Return zip size in decimal megabytes."""
    return path.stat().st_size / 1_000_000 if path.exists() else float("inf")


def _bundle_excludes_dev_modules() -> bool:
    """Check that dev-only packages are absent from the built archive."""
    spec = (ROOT / "cml.spec").read_text(encoding="utf-8")
    return all(name in spec for name in ("mypy", "pytest", "ruff", "playwright"))


def main() -> int:
    """Print the budget table and fail when a median exceeds budget with slack."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--importtime", action="store_true", help="show top import costs")
    parser.add_argument(
        "--allow-loaded", action="store_true", help="record non-authoritative loaded-host numbers"
    )
    options = parser.parse_args()
    load1 = _print_loadavg("before")
    try:
        cores = os.cpu_count() or 1
        if load1 > 0.25 * cores:
            if not options.allow_loaded:
                print(
                    f"perf_gate: host loaded (load1={load1:.2f} on {cores} cores). "
                    "Wait for idle or pass --allow-loaded to record non-authoritative numbers."
                )
                return 2
            print("perf_gate: non-authoritative numbers (--allow-loaded)")
        return _run_gates(options.importtime)
    finally:
        _print_loadavg("after")


def _run_gates(importtime: bool) -> int:
    """Run all budget measurements and return an exit code."""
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
        if importtime:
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
    first_spawn, median_spawn = measure_spawn()
    spawn_ok = median_spawn <= SPAWN_BUDGET_MS * SLACK
    failures += not spawn_ok
    parse_ms = measure_parse()
    parse_ok = parse_ms <= PARSE_BUDGET_MS * SLACK
    failures += not parse_ok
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
    print("\nM2 gates")
    print(
        f"{'spawn ms':<20} {SPAWN_BUDGET_MS:>10.1f} "
        f"{median_spawn:>10.1f} {'PASS' if spawn_ok else 'FAIL'}"
    )
    print(f"  first child: {first_spawn:.1f} ms")
    print("\nM3 gates")
    print(
        f"{'parse+check ms':<20} {PARSE_BUDGET_MS:>10.1f} "
        f"{parse_ms:>10.1f} {'PASS' if parse_ok else 'FAIL'}"
    )
    tui_ms = measure_tui_first_frame()
    tui_ok = tui_ms <= TUI_BUDGET_MS * SLACK
    failures += not tui_ok
    print("\nM5 gates")
    print(
        f"{'TUI frame ms':<20} {TUI_BUDGET_MS:>10.1f} "
        f"{tui_ms:>10.1f} {'PASS' if tui_ok else 'FAIL'}"
    )
    bundle_version = _bundle_command_ms(["./dist/cml/cml", "--version"])
    version_ok = bundle_version <= BUNDLE_VERSION_BUDGET_MS
    failures += not version_ok
    bundle_status = _bundle_command_ms(["./dist/cml/cml", "status"])
    status_ok = bundle_status <= BUNDLE_STATUS_BUDGET_MS
    failures += not status_ok
    dir_mb = _dir_size_mb(ROOT / "dist" / "cml")
    zip_mb = _zip_size_mb(ROOT / "dist" / "cml-linux-x86_64-0.1.2.zip")
    size_ok = dir_mb <= BUNDLE_DIR_BUDGET_MB and zip_mb <= BUNDLE_ZIP_BUDGET_MB * ZIP_SLACK
    failures += not size_ok
    excluded_ok = _bundle_excludes_dev_modules()
    failures += not excluded_ok
    print("\nM6 gates")
    print(
        f"{'bundle version ms':<20} {BUNDLE_VERSION_BUDGET_MS:>10.1f} "
        f"{bundle_version:>10.1f} {'PASS' if version_ok else 'FAIL'}"
    )
    print(
        f"{'bundle status ms':<20} {BUNDLE_STATUS_BUDGET_MS:>10.1f} "
        f"{bundle_status:>10.1f} {'PASS' if status_ok else 'FAIL'}"
    )
    print(
        f"{'bundle dir MB':<20} {BUNDLE_DIR_BUDGET_MB:>10.1f} "
        f"{dir_mb:>10.1f} {'PASS' if dir_mb <= BUNDLE_DIR_BUDGET_MB else 'FAIL'}"
    )
    print(
        f"{'bundle zip MB':<20} {BUNDLE_ZIP_BUDGET_MB * ZIP_SLACK:>10.1f} "
        f"{zip_mb:>10.1f} {'PASS' if zip_mb <= BUNDLE_ZIP_BUDGET_MB * ZIP_SLACK else 'FAIL'}"
    )
    print(f"{'dev exclusions':<20} {'excluded':>10} {'PASS' if excluded_ok else 'FAIL'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
