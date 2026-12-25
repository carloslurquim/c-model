"""Doctor command stub for the M0 milestone."""

from __future__ import annotations

import json
import platform
from argparse import Namespace

from ... import __version__
from ...app import RuntimeContext


def run(args: Namespace, context: RuntimeContext) -> int:
    """Print environment diagnostics without importing heavy dependencies."""
    perf: dict[str, str] = {}
    if getattr(args, "perf", False):
        perf["budget_gate"] = "scripts/perf_gate.py checks version and help in M0"
    data = {
        "version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "config": str(context.paths.config_file),
        "state_db": str(context.paths.state_db),
        "model": context.config.core.model,
        "ollama_host": context.config.ollama.host,
        "checks": {
            "ollama": "not_checked_m0",
            "landlock_abi": "not_checked_m0",
            "sandbox": "not_checked_m0",
            "bundle": "not_checked_m0",
        },
        "perf": perf,
    }
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "ok": True,
                    "command": "doctor",
                    "data": data,
                    "error": None,
                    "metrics": {},
                }
            )
        )
        return 0
    print("cml doctor")
    for key in ("version", "python", "platform", "config", "state_db", "model", "ollama_host"):
        print(f"{key}: {data[key]}")
    print("note: LLM, sandbox, and bundle checks are not implemented in M0")
    if perf:
        print(f"perf: {perf['budget_gate']}")
    return 0
