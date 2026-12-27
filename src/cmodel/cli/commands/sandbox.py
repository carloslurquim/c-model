"""Run an arbitrary command under the C-Model sandbox policy."""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import shutil
import signal
import sys
import time
from collections.abc import Sequence
from multiprocessing import get_context
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from pathlib import Path
from typing import Any

from ..._sandbox import linux as sandbox_linux
from ..._sandbox.landlock import apply as apply_landlock
from ..._sandbox.policy import CapabilitySet
from ..._sandbox.rlimits import apply as apply_rlimits
from ...app import RuntimeContext
from ...config import strict_sandbox
from ...errors import EXIT_LIMIT, CmlError
from .. import style

_CONTEXT = get_context("spawn")
_SAFE_ENV = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DENIED_ENV = (
    "LD_",
    "PYTHON",
    "CML_",
    "CMODEL_",
    "BASH_ENV",
    "ENV",
    "IFS",
    "SHELLOPTS",
    "PS4",
)


def _external_child(
    connection: Connection,
    pid_connection: Connection,
    argv: Sequence[str],
    policy: CapabilitySet,
    limits: dict[str, Any],
    cwd: str,
    executable: str,
    extra_exec: tuple[str, ...],
    strict: bool,
    environment: dict[str, str],
) -> None:
    """Apply restrictions in the PID namespace and exec the target command."""
    try:
        isolation = sandbox_linux.enter_pid_namespace(
            strict=strict, report_pid=pid_connection
        )
        os.setsid()
        sandbox_linux.set_no_new_privs()
        os.chdir(cwd)
        status = apply_landlock(
            policy,
            script_dir=Path(cwd),
            cwd=Path(cwd),
            strict=strict,
            extra_exec=tuple(Path(item) for item in extra_exec),
        )
        status.update(isolation)
        isolated = isolation.get("pid_namespace") == "active"
        status.update(apply_rlimits(limits, pid_isolated=isolated, strict=strict))
        connection.send(status)
        connection.close()
        os.execve(executable, list(argv), environment)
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


def _environment(names: tuple[str, ...], cwd: str) -> dict[str, str]:
    """Build the minimal child environment with explicit pass-through names."""
    env = {"PATH": "/usr/bin:/bin", "HOME": cwd, "LANG": "C.UTF-8"}
    for name in names:
        if not _SAFE_ENV.fullmatch(name) or name.startswith(_DENIED_ENV) or name in env:
            raise CmlError("CML-CFG-002", f"environment variable cannot be passed: {name}")
        if name in os.environ:
            env[name] = os.environ[name]
    return env


def _stop(process: BaseProcess, pgid: int | None) -> None:
    """Stop the child with SIGTERM, escalating to SIGKILL."""
    from ...runtime.supervisor import _terminate

    if pgid is not None and process.is_alive():
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pgid, signal.SIGTERM)
    else:
        _terminate(process, signal.SIGTERM)
    process.join(0.5)
    if process.is_alive():
        if pgid is not None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(pgid, signal.SIGKILL)
        else:
            _terminate(process, signal.SIGKILL)
        process.join(0.5)
    if process.is_alive():
        _terminate(process, signal.SIGKILL)
        process.join(0.5)


def _reported_pid(
    pid_parent: Connection, fallback: int | None, status_parent: Connection, deadline: float
) -> int | None:
    """Read the namespace child PID before the status pipe can win the race."""
    while time.monotonic() < deadline:
        if pid_parent.poll(0.01):
            try:
                return int(pid_parent.recv())
            except (EOFError, OSError):
                return fallback
        if status_parent.poll(0):
            break
    return fallback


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
    timeout = getattr(args, "timeout", None)
    if timeout is not None and timeout <= 0:
        raise CmlError("CML-CFG-002", "sandbox timeout must be positive")
    environment = _environment(
        (*context.config.sandbox.env_passthrough, *getattr(args, "env", [])), str(cwd)
    )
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
    pid_parent, pid_child = _CONTEXT.Pipe(duplex=False)
    process = _CONTEXT.Process(
        target=_external_child,
        args=(
            child,
            pid_child,
            argv,
            policy,
            {
                "max_memory_mb": limits.max_memory_mb,
                "max_wall_ms": limits.max_wall_ms,
                "max_output_bytes": limits.max_output_bytes,
                "max_spawned_jobs": limits.max_spawned_jobs,
            },
            str(cwd),
            executable,
            (executable,),
            strict_sandbox(args, context.config),
            environment,
        ),
    )
    timeout_s = limits.max_wall_ms / 1000 if timeout is None else timeout
    deadline = time.monotonic() + timeout_s
    timed_out = False
    pgid: int | None = None
    process.start()
    child.close()
    pid_child.close()
    pgid = _reported_pid(pid_parent, process.pid, parent, deadline)
    try:
        status_received = False
        while not status_received and process.is_alive() and time.monotonic() < deadline:
            if parent.poll(max(0.01, min(0.05, deadline - time.monotonic()))):
                status = parent.recv()
                status_received = True
                if getattr(args, "verbose", False) and isinstance(status, dict):
                    sys.stderr.write(f"sandbox: {status}\n")
        if not status_received and process.is_alive() and time.monotonic() >= deadline:
            timed_out = True
        while process.is_alive() and not timed_out and time.monotonic() < deadline:
            process.join(max(0.01, min(0.05, deadline - time.monotonic())))
        if process.is_alive() and time.monotonic() >= deadline:
            timed_out = True
        if timed_out:
            if pgid == process.pid and pid_parent.poll(0.01):
                pgid = int(pid_parent.recv())
            _stop(process, pgid)
            sys.stderr.write(f"cml: sandbox timed out after {timeout_s:g}s\n")
            return EXIT_LIMIT
        process.join(0)
        return int(process.exitcode or 0)
    finally:
        parent.close()
        pid_parent.close()
        if process.is_alive():
            _stop(process, pgid)
