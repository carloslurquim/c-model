"""Measure TUI first-frame time from a minimal interpreter process."""

from __future__ import annotations

import asyncio
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


async def sample() -> float:
    """Return one first-frame duration in milliseconds."""
    from cml.tui.app import CmlApp

    app = CmlApp(env={"CML_ASCII": "1"})
    started = time.perf_counter()
    async with app.run_test() as pilot:
        await pilot.pause()
    return (time.perf_counter() - started) * 1000


def main() -> None:
    """Print the median first-frame duration."""
    values = [asyncio.run(sample()) for _ in range(7)]
    print(f"{statistics.median(values[2:]):.1f}")


if __name__ == "__main__":
    main()
