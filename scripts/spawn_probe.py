"""Measure sandbox child spawn overhead from a minimal interpreter process."""

from __future__ import annotations

import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cmodel._sandbox.policy import CapabilitySet
from cmodel.config import LimitsConfig
from cmodel.runtime.protocol import ScriptRequest
from cmodel.runtime.supervisor import Supervisor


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
