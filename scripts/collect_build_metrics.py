#!/usr/bin/env python3
"""Collect minimal command timings without recording host information."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMANDS = ("--version", "--help", "status", "doctor", "config path", "config show")


def measure(command: list[str], env: dict[str, str]) -> float:
    started = time.perf_counter()
    subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
        check=True,
    )
    return round((time.perf_counter() - started) * 1000, 3)


def main() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from cmodel.version import release_version

    version = release_version()
    try:
        git_sha = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        git_sha = "unknown"
    metrics: dict[str, float | int] = {}
    with tempfile.TemporaryDirectory(prefix="cml-metrics-") as temporary:
        home = Path(temporary)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / "config"),
            "XDG_DATA_HOME": str(home / "data"),
            "PYTHONPATH": str(ROOT / "src"),
            "NO_COLOR": "1",
        }
        for name in COMMANDS:
            args = name.split()
            key = name.replace(" ", "_").replace("-", "")
            metrics[f"source_{key}_ms"] = measure([sys.executable, "-m", "cmodel", *args], env)
            metrics[f"bundle_{key}_ms"] = measure([str(ROOT / "dist/cml/cml"), *args], env)
    metrics["bundle_dir_bytes"] = sum(
        path.stat().st_size for path in (ROOT / "dist/cml").rglob("*") if path.is_file()
    )
    metrics["bundle_zip_bytes"] = (ROOT / f"dist/cml-linux-x86_64-{version}.zip").stat().st_size
    payload = {
        "schema_version": 1,
        "version": version,
        "git_sha": git_sha,
        "reference_profile": "linux-x86_64-synthetic",
        "condition": "ci-or-local",
        "metrics": metrics,
    }
    output = ROOT / f"dist/metrics-{version}-{git_sha}.json"
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (ROOT / "dist/metrics-latest.json").write_text(
        output.read_text(encoding="utf-8"), encoding="utf-8"
    )
    print(output.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
