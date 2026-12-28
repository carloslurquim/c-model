"""Synthetic performance estimator formulas and output."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from scripts.estimate_perf import estimates


def target(
    cores: float = 4, cpu: float = 2, disk: float = 3, memory: float = 1
) -> argparse.Namespace:
    return argparse.Namespace(cores=cores, cpu_factor=cpu, disk_factor=disk, memory_factor=memory)


def test_estimator_scales_cpu_io_and_size() -> None:
    profile = {"cores": 8, "cpu_factor": 1.0, "disk_factor": 1.0}
    result = estimates(
        profile,
        {"source_version_ms": 10.0, "source_status_ms": 20.0, "bundle_zip_bytes": 100.0},
        target(),
    )
    assert result == {
        "source_version_ms": 40.0,
        "source_status_ms": 60.0,
        "bundle_zip_bytes": 100.0,
    }


def test_estimator_prints_approximation(tmp_path: Path) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(
        json.dumps({"cores": 8, "cpu_factor": 1.0, "disk_factor": 1.0}), encoding="utf-8"
    )
    metrics = tmp_path / "metrics.json"
    metrics.write_text(json.dumps({"metrics": {"source_version_ms": 10}}), encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "scripts/estimate_perf.py",
            "--profile",
            str(profile),
            "--metrics",
            str(metrics),
            "--cores",
            "4",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "~ source_version_ms: 20.0 ms" in result.stdout
    assert "approximation, not benchmark" in result.stdout
