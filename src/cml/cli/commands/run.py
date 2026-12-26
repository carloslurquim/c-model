"""Run a CM script in a sandboxed child process."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from ...app import RuntimeContext
from ...config import strict_sandbox
from ...dsl.parser import parse
from ...dsl.typesys import check
from ...errors import CM_EXIT_CODES, CmError, CmlError
from ...logging import log_event
from ...runtime.protocol import ScriptRequest
from ...runtime.supervisor import Supervisor
from ...sandbox.policy import CapabilitySet
from .. import style

_MAX_SCRIPT_BYTES = 512 * 1024


def _script_args(values: list[str]) -> dict[str, Any]:
    """Parse --arg k=v values into a JSON-native mapping."""
    result: dict[str, Any] = {}
    for value in values:
        if "=" not in value:
            raise CmlError("CML-CFG-002", f"invalid --arg: {value}")
        key, item = value.split("=", 1)
        try:
            result[key] = json.loads(item)
        except ValueError:
            result[key] = item
    return result


def _policy(
    args: argparse.Namespace, source: str, cwd: Path
) -> tuple[CapabilitySet, dict[str, Any]]:
    """Build the policy from the script pragma with cwd-relative roots added."""
    program = parse(source, args.path)
    values = program.pragmas[0].args if program.pragmas else {}
    policy = CapabilitySet.from_mapping(values)
    check(program, policy)
    additional_read = [str(cwd / root) for root in policy.fs_read if not Path(root).is_absolute()]
    additional_write = [str(cwd / root) for root in policy.fs_write if not Path(root).is_absolute()]
    policy = policy.with_paths(fs_read=additional_read, fs_write=additional_write)
    return policy, values


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Parse, typecheck, and run one CM script."""
    path = Path(args.path)
    data = path.read_bytes()
    if len(data) > _MAX_SCRIPT_BYTES:
        raise CmError("CM-E604", "script exceeds 512 KiB")
    source = data.decode("utf-8")
    cwd = Path.cwd()
    script_dir = path.resolve().parent
    policy, declared = _policy(args, source, cwd)
    script_hash = hashlib.sha256(data).hexdigest()
    logger = logging.getLogger("cml")
    log_event(logger, "run_start", code=None, **policy.audit(script_hash))
    core = context.config.core
    config = {
        "model": core.model,
        "ollama_host": context.config.ollama.host,
        "timeout_s": core.timeout_s,
        "max_llm_calls": context.config.limits.max_llm_calls,
    }
    request = ScriptRequest(
        id=script_hash[:12],
        operation="cm.run",
        args=[source, _script_args(args.arg).get("flow"), _script_args(args.arg)],
        policy=policy,
        limits=context.config.limits,
        script_dir=str(script_dir),
        cwd=str(cwd),
        timeout_s=args.timeout or context.config.limits.max_wall_ms / 1000,
        strict_sandbox=strict_sandbox(args, context.config, os.environ),
        landlock_mode=context.config.sandbox.landlock,
        config={
            **config,
            "experiment_browser": context.config.experiments.browser,
            "experiment_jobs": context.config.experiments.jobs,
            "experiment_api": context.config.experiments.api,
        },
        state_db=str(context.paths.state_db),
        script_hash=script_hash,
    )
    def submit() -> Any:
        return Supervisor().submit(request)

    try:
        with style.spinner("running", submit) as submitted:
            result = submitted
    except KeyboardInterrupt:
        style.console(stderr=True).print(style.dim("cancelled"))
        return 130
    log_event(
        logger,
        "run_end",
        code=(result.error or {}).get("code"),
        script_hash=script_hash,
        ok=result.ok,
        metrics=result.metrics,
    )
    if not result.ok:
        error = result.error or {"code": "CM-E504", "message": "script failed"}
        stderr = f"error[{error['code']}]: {error['message']}\n"
        if getattr(args, "json", False):
            print(
                json.dumps(
                    {
                        "ok": False,
                        "command": "run",
                        "data": {},
                        "error": error,
                        "metrics": result.metrics,
                    }
                )
            )
            return CM_EXIT_CODES.get(error["code"], 4)
        style.console(stderr=True).print(style.error(stderr.rstrip("\n")))
        if declared:
            sys.stderr.write(f"note: declared capabilities: {json.dumps(declared)}\n")
        return CM_EXIT_CODES.get(error["code"], 4)
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "ok": True,
                    "command": "run",
                    "data": {"result": result.value, "caps": declared},
                    "error": None,
                    "metrics": result.metrics,
                }
            )
        )
    else:
        style.print_ok(f"run ok: {path}")
    return 0
