"""Measure sandbox child spawn overhead from a minimal interpreter process."""

from __future__ import annotations

import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cml.config import LimitsConfig
from cml.runtime.protocol import ScriptRequest
from cml.runtime.supervisor import Supervisor
from cml.sandbox.policy import CapabilitySet


def main() -> None:
    """Print first and median spawn-to-Hello times in milliseconds."""
    samples: list[float] = []
    for _ in range(11):
        result = Supervisor().submit(
            ScriptRequest(
                id="perf",
                operation="echo",
                args=[],
                policy=CapabilitySet(),
                limits=LimitsConfig(),
                script_dir="/tmp",
                cwd="/tmp",
                timeout_s=5,
            )
        )
        if not result.ok:
            raise RuntimeError("sandbox child failed during spawn measurement")
        samples.append(float(result.metrics["spawn_ms"]))
    print(f"{samples[0]:.1f} {statistics.median(samples[2:]):.1f}")


if __name__ == "__main__":
    main()
