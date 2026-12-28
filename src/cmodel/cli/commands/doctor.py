"""Environment diagnostics, sandbox status, and performance summary."""

from __future__ import annotations

import json
import platform
import urllib.error
import urllib.request
from argparse import Namespace

from ... import __version__
from ..._sandbox.landlock import probe_rules
from ..._sandbox.linux import landlock_abi
from ...app import RuntimeContext
from ...errors import LLM_EXIT_CODES
from .. import style
from ..output import emit_json


def _fetch_json(url: str, timeout: float = 2.0) -> dict[str, object] | None:
    """Fetch one JSON document from the configured Ollama host."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return None
    return payload if isinstance(payload, dict) else None


def run(args: Namespace, context: RuntimeContext) -> int:
    """Print environment diagnostics without importing heavy dependencies."""
    perf: dict[str, str] = {}
    if getattr(args, "perf", False):
        perf["budget_gate"] = "scripts/perf_gate.py checks all milestone budgets"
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
    abi = landlock_abi()
    probe = probe_rules()
    rules_status = str(probe["status"])
    reason = str(probe["reason"])
    rules_display = "active" if rules_status == "active" else f"degraded ({reason})"
    sandbox_summary = (
        "interpreter capabilities + rlimits + Landlock rules"
        if rules_status == "active"
        else "interpreter capabilities + rlimits (kernel enforcement degraded)"
    )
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
        "landlock_abi": abi,
        "landlock_rules": rules_display,
        "sandbox": sandbox_summary,
        "kernel": platform.release(),
        "checks": {
            "ollama": "ok" if reachable else "unreachable",
            "landlock_abi": "detected" if abi is not None else "unavailable",
            "sandbox": "effective",
            "bundle": "checked at build time",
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
        emit_json("doctor", data=data, error=error)
        return 0 if reachable else LLM_EXIT_CODES["CML-LLM-001"]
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
        "landlock_rules",
        "kernel",
    )
    styles: dict[str, str] = {}
    for key in keys:
        value = str(data[key])
        if key.startswith("landlock") and ("degraded" in value or "unavailable" in value):
            styles[key] = style.WARN
        elif key in {"ollama_reachable", "default_model_present"} and data[key] is False:
            styles[key] = style.ERROR
    style.print_heading("cml doctor")
    style.print_kv([(key, str(data[key])) for key in keys], styles=styles)
    if not reachable:
        style.print_info(f"instructions: {instructions}")
    style.print_info(f"sandbox: {sandbox_summary}")
    style.print_info("note: bundle budget checks are recorded in STATUS.md")
    if perf:
        style.print_info(f"perf: {perf['budget_gate']}")
    return 0
