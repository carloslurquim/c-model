"""Run a Python script in a sandboxed child process."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from ..._sandbox.policy import CapabilitySet
from ...app import RuntimeContext
from ...config import strict_sandbox
from ...errors import CM_EXIT_CODES, CmError
from ...logging import log_event
from ...runtime.protocol import ScriptRequest
from ...runtime.supervisor import Supervisor
from .. import style


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    if args.command == "repl":
        raise CmError("CM-E708", "CM repl is archived in .internal/experimental/cm/")
    path = Path(args.path)
    if path.suffix != ".py":
        raise CmError(
            "CM-E708",
            "only .py scripts are supported; CM is archived in .internal/experimental/cm/",
        )
    data = path.read_bytes()
    if len(data) > 512 * 1024:
        raise CmError("CM-E604", "script exceeds 512 KiB")
    script_hash = hashlib.sha256(data).hexdigest()
    logger = logging.getLogger("cml")
    log_event(logger, "run_start", code=None, script_hash=script_hash, language="python")
    request = ScriptRequest(
        id=script_hash[:12],
        operation="python.run",
        args=[str(path.resolve())],
        policy=CapabilitySet(),
        limits=context.config.limits,
        script_dir=str(path.resolve().parent),
        cwd=str(Path.cwd()),
        timeout_s=args.timeout or context.config.limits.max_wall_ms / 1000,
        strict_sandbox=strict_sandbox(args, context.config, os.environ),
        landlock_mode=context.config.sandbox.landlock,
        config={"model": context.config.core.model, "ollama_host": context.config.ollama.host},
        state_db=str(context.paths.state_db),
        script_hash=script_hash,
    )

    def submit() -> Any:
        return Supervisor(on_message=_forward).submit(request)

    try:
        with style.spinner("running", submit) as result:
            pass
    except KeyboardInterrupt:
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
        style.print_error(error["code"], error["message"])
        return CM_EXIT_CODES.get(error["code"], 4)
    if getattr(args, "json", False):
        print(
            json.dumps(
                {"ok": True, "command": "run", "data": {}, "error": None, "metrics": result.metrics}
            )
        )
    return 0


def _forward(message: Any) -> None:
    if message.type == "Log":
        stream = sys.stderr if message.payload.get("stream") == "stderr" else sys.stdout
        stream.write(str(message.payload.get("text", "")))
        stream.flush()
