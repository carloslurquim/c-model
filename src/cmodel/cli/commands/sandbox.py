"""Run an arbitrary command under the C-Model sandbox policy."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from collections.abc import Sequence
from multiprocessing import get_context
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

from ..._sandbox import linux as sandbox_linux
from ..._sandbox.landlock import apply as apply_landlock
from ..._sandbox.policy import CapabilitySet
from ..._sandbox.rlimits import apply as apply_rlimits
from ...app import RuntimeContext
from ...config import strict_sandbox
from .. import style

_CONTEXT = get_context("spawn")


def _external_child(
    connection: Connection,
    argv: Sequence[str],
    policy: CapabilitySet,
    limits: dict[str, Any],
    cwd: str,
    extra_exec: tuple[str, ...],
    strict: bool,
) -> None:
    """Apply restrictions and replace this process with the target command."""
    try:
        sandbox_linux.set_no_new_privs()
        os.chdir(cwd)
        status = apply_landlock(
            policy,
            script_dir=Path(cwd),
            cwd=Path(cwd),
            strict=strict,
            extra_exec=tuple(Path(item) for item in extra_exec),
        )
        status.update(apply_rlimits(limits))
        connection.send(status)
        connection.close()
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", cwd),
            "LANG": os.environ.get("LANG", "C.UTF-8"),
        }
        os.execvpe(argv[0], list(argv), env)
    except BaseException as exc:
        sys.stderr.write(f"cml: sandbox command failed: {exc}\n")
        connection.close()
        raise SystemExit(3) from exc


def _argv(args: argparse.Namespace) -> list[str]:
    """Strip the argparse REMAINDER separator from the command."""
    values = list(args.argv)
    if values and values[0] == "--":
        values.pop(0)
    return values


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run a command with read-only cwd and no network by default."""
    argv = _argv(args)
    if not argv:
        style.console(stderr=True).print(
            style.warn("usage: cml sandbox [--read DIR] ... -- cmd...")
        )
        return 1
    cwd = Path.cwd()
    executable = shutil.which(argv[0])
    if executable is None:
        style.console(stderr=True).print(style.error(f"command not found: {argv[0]}"))
        return 2
    policy = CapabilitySet.from_mapping(
        {
            "fs_read": [str(cwd), *args.read],
            "fs_write": list(args.write),
            "net": bool(args.net),
            "exec": bool(args.exec),
        }
    )
    limits = context.config.limits
    parent, child = _CONTEXT.Pipe(duplex=True)
    process = _CONTEXT.Process(
        target=_external_child,
        args=(
            child,
            argv,
            policy,
            {
                "max_memory_mb": limits.max_memory_mb,
                "max_wall_ms": limits.max_wall_ms,
                "max_output_bytes": limits.max_output_bytes,
                "max_spawned_jobs": limits.max_spawned_jobs,
            },
            str(cwd),
            (executable,),
            strict_sandbox(args, context.config),
        ),
    )
    process.start()
    child.close()
    if parent.poll(5.0):
        status = parent.recv()
        if getattr(args, "verbose", False) and isinstance(status, dict):
            sys.stderr.write(f"sandbox: {status}\n")
    parent.close()
    process.join()
    return int(process.exitcode or 0)
