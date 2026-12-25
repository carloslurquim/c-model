"""Doctor command stub for the M0 milestone."""

from __future__ import annotations

import json
import platform
import urllib.error
import urllib.request
from argparse import Namespace
from ctypes import CDLL, c_long, c_void_p

from ... import __version__
from ...app import RuntimeContext
from ...errors import LLM_EXIT_CODES, LlmError

_LANDLOCK_CREATE_RULESET = 444
_LANDLOCK_CREATE_RULESET_VERSION = 1


def _landlock_abi() -> int | None:
    """Return the kernel Landlock ABI version without applying a ruleset."""
    try:
        libc = CDLL(None, use_errno=True)
        syscall = libc.syscall
        syscall.restype = c_long
        syscall.argtypes = (c_long, c_void_p, c_long, c_long)
        version = syscall(_LANDLOCK_CREATE_RULESET, None, 0, _LANDLOCK_CREATE_RULESET_VERSION)
    except AttributeError, OSError:
        return None
    return int(version) if version >= 0 else None


def _fetch_json(url: str, timeout: float = 2.0) -> dict[str, object] | None:
    """Fetch one JSON document from the configured Ollama host."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError, OSError, ValueError, TimeoutError:
        return None
    return payload if isinstance(payload, dict) else None


def run(args: Namespace, context: RuntimeContext) -> int:
    """Print environment diagnostics without importing heavy dependencies."""
    perf: dict[str, str] = {}
    if getattr(args, "perf", False):
        perf["budget_gate"] = "scripts/perf_gate.py checks version and help in M0"
    base = context.config.ollama.host.rstrip("/")
    version = _fetch_json(f"{base}/api/version")
    reachable = version is not None
    tags = _fetch_json(f"{base}/api/tags") if reachable else None
    raw_models = tags.get("models") if tags is not None else None
    models = raw_models if isinstance(raw_models, list) else []
    names = [
        item.get("name", "")
        for item in models
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    ]
    default_model = context.config.core.model
    data = {
        "version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "config": str(context.paths.config_file),
        "state_db": str(context.paths.state_db),
        "model": context.config.core.model,
        "ollama_host": context.config.ollama.host,
        "ollama_reachable": reachable,
        "ollama_version": version.get("version") if version else None,
        "models_count": len(names),
        "default_model_present": default_model in names,
        "landlock_abi": _landlock_abi(),
        "kernel": platform.release(),
        "checks": {
            "ollama": "ok" if reachable else "unreachable",
            "landlock_abi": "detect_only",
            "sandbox": "not_checked_m0",
            "bundle": "not_checked_m0",
        },
        "perf": perf,
    }
    error = None
    instructions = (
        "install Ollama from https://ollama.com/download and start it, "
        "then run 'cml pull " + default_model + "'"
    )
    if not reachable:
        error = {
            "code": "CML-LLM-001",
            "message": "ollama is unreachable at " + base,
        }
        data["instructions"] = instructions
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "ok": reachable,
                    "command": "doctor",
                    "data": data,
                    "error": error,
                    "metrics": {},
                }
            )
        )
        return 0 if reachable else LLM_EXIT_CODES["CML-LLM-001"]
    print("cml doctor")
    keys = (
        "version",
        "python",
        "platform",
        "config",
        "state_db",
        "model",
        "ollama_host",
        "ollama_reachable",
        "ollama_version",
        "models_count",
        "default_model_present",
        "landlock_abi",
        "kernel",
    )
    for key in keys:
        print(f"{key}: {data[key]}")
    if not reachable:
        raise LlmError("CML-LLM-001", instructions)
    print("note: sandbox enforcement and bundle checks are not implemented in M1")
    if perf:
        print(f"perf: {perf['budget_gate']}")
    return 0
