"""Spawn-based child supervisor with bounded JSON IPC and kill escalation."""

from __future__ import annotations

import contextlib
import json
import multiprocessing
import os
import select
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from multiprocessing.process import BaseProcess
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .protocol import Message, ScriptRequest, ScriptResult

_CONTEXT = multiprocessing.get_context("spawn")
_POLL_INTERVAL = 0.005


def _running(process: BaseProcess | subprocess.Popen[bytes] | _SubprocessHandle) -> bool:
    """Return True only while the process still holds its PID."""
    if isinstance(process, subprocess.Popen):
        return process.poll() is None
    return process.is_alive()


def _terminate(
    process: BaseProcess | subprocess.Popen[bytes] | _SubprocessHandle, signum: int
) -> None:
    """Signal the child process group when the child owns one."""
    if not _running(process):
        return
    pid = process.pid
    if pid is None:
        return
    try:
        if os.getpgid(pid) == pid:
            os.killpg(pid, signum)
            return
    except ProcessLookupError:
        return
    except PermissionError:
        pass
    try:
        if signum == signal.SIGKILL:
            process.kill()
        else:
            process.terminate()
    except ProcessLookupError:
        pass


class _LineConnection:
    """Newline-delimited transport used by the frozen child process."""

    def __init__(self, reader: Any, writer: Any) -> None:
        self.reader = reader
        self.writer = writer

    def send(self, value: str) -> None:
        """Write one IPC line."""
        self.writer.write(value.rstrip("\n").encode("utf-8") + b"\n")
        self.writer.flush()

    def recv(self) -> str:
        """Read one IPC line."""
        line = self.reader.readline()
        if not line:
            raise EOFError
        text = line.decode("utf-8").rstrip("\n")
        return str(text)

    def poll(self, timeout: float = 0.0) -> bool:
        """Return True when a line is available within the timeout."""
        return bool(select.select([self.reader], [], [], timeout)[0])

    def close(self) -> None:
        """Flush the transport without closing inherited streams."""
        self.writer.flush()


class _SubprocessHandle:
    """Process-compatible wrapper around a frozen child."""

    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self.process = process

    @property
    def pid(self) -> int:
        return self.process.pid

    def start(self) -> None:
        """Frozen children start when Popen is created."""

    def is_alive(self) -> bool:
        """Return True while the child is running."""
        return self.process.poll() is None

    @property
    def exitcode(self) -> int | None:
        """Return the child exit status."""
        return self.process.returncode

    def join(self, timeout: float) -> None:
        """Wait up to timeout seconds for the child."""
        try:
            self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return

    def kill(self) -> None:
        """Kill the child."""
        self.process.kill()

    def terminate(self) -> None:
        """Terminate the child."""
        self.process.terminate()


def child_main() -> int:
    """Run one frozen worker using stdin and stdout as IPC streams."""
    _worker_main(_LineConnection(sys.stdin.buffer, sys.stdout.buffer))
    return 0


def _send(connection: Any, kind: str, **payload: Any) -> None:
    """Send one minimal IPC envelope without importing the full protocol."""
    envelope = {
        "id": f"child-{time.time_ns()}",
        "type": kind,
        "ts": str(time.time()),
        **payload,
    }
    connection.send(json.dumps(envelope, separators=(",", ":")))


def _worker_main(connection: Any) -> None:
    """Set up the sandbox, execute a request, and stream IPC messages."""
    try:
        with contextlib.suppress(OSError):
            os.setsid()
        raw = connection.recv()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        incoming = json.loads(raw) if isinstance(raw, str) else {}
        if not isinstance(incoming, dict) or incoming.get("type") != "Call":
            _send(connection, "Error", code="CM-E703", message="invalid Call")
            return
        _send(connection, "Hello", operation=incoming.get("operation"))
        from pathlib import Path

        from .._sandbox import linux as sandbox_linux
        from .._sandbox.landlock import apply as apply_landlock
        from .._sandbox.rlimits import apply as apply_rlimits
        from .protocol import ScriptRequest

        try:
            request = ScriptRequest.from_object(incoming.get("request"))
        except (KeyError, TypeError, ValueError):
            _send(connection, "Error", code="CM-E703", message="invalid request")
            return
        sandbox_status: dict[str, Any] = {}
        sandbox_status.update(
            sandbox_linux.enter_pid_namespace(strict=request.strict_sandbox)
        )
        sandbox_linux.set_no_new_privs()
        limits = {
            "max_memory_mb": request.limits.max_memory_mb,
            "max_wall_ms": request.limits.max_wall_ms,
            "max_output_bytes": request.limits.max_output_bytes,
            "max_spawned_jobs": request.limits.max_spawned_jobs,
        }
        sandbox_status.update(
            apply_landlock(
            request.policy,
            script_dir=Path(request.script_dir),
            cwd=Path(request.cwd),
            strict=request.strict_sandbox,
            mode=request.landlock_mode,
            extra_exec=tuple(Path(item) for item in request.extra_exec),
            state_db=Path(request.state_db) if request.state_db else None,
            )
        )
        isolated = sandbox_status.get("pid_namespace") == "active"
        sandbox_status.update(
            apply_rlimits(limits, pid_isolated=isolated, strict=request.strict_sandbox)
        )
        _send(connection, "Caps", status=sandbox_status)
        from .executor import execute

        class Output:
            def __init__(self) -> None:
                self.remaining = request.limits.max_output_bytes

            def write(self, text: str) -> int:
                if len(text.encode()) > self.remaining:
                    from ..errors import CmError

                    raise CmError("CM-E603", "script output limit exceeded")
                self.remaining -= len(text.encode())
                if text:
                    _send(connection, "Log", stream="stdout", text=text)
                return len(text)

            def flush(self) -> None:
                pass

        if request.operation == "python.run":
            with contextlib.redirect_stdout(Output()), contextlib.redirect_stderr(Output()):
                result = execute(request)
        else:
            result = execute(request)
        _send(
            connection,
            "Result",
            ok=result.ok,
            value=result.value,
            error=result.error,
            metrics=result.metrics,
        )
        _send(connection, "Done", ok=result.ok)
    except BaseException as exc:
        code = getattr(exc, "code", "CM-E703")
        text = getattr(exc, "message", str(exc))
        _send(connection, "Error", code=code, message=text)
    finally:
        connection.close()


class Supervisor:
    """Own one spawned child at a time and enforce per-call deadlines."""

    def __init__(self, *, on_message: Callable[[Message], None] | None = None) -> None:
        self.on_message = on_message

    def submit(self, request: ScriptRequest) -> ScriptResult:
        """Run one request in a fresh child and return its bounded result."""
        from .protocol import Message, ScriptResult, message

        if getattr(sys, "frozen", False):
            frozen = subprocess.Popen(
                [sys.executable, "--cml-child"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            assert frozen.stdout is not None and frozen.stdin is not None
            parent: Any = _LineConnection(frozen.stdout, frozen.stdin)
            child: Any = None
            process: Any = _SubprocessHandle(frozen)
        else:
            mp_parent, child = _CONTEXT.Pipe(duplex=True)
            parent = mp_parent
            process = _CONTEXT.Process(target=_worker_main, args=(child,), daemon=True)
        started = time.monotonic()
        process.start()
        if child is not None:
            child.close()
        parent.send(message("Call", request=request.to_object()).to_json())
        deadline = started + request.timeout_s
        result: ScriptResult | None = None
        error: dict[str, str] | None = None
        sandbox_status: dict[str, Any] = {}
        timed_out = False
        try:
            while time.monotonic() < deadline:
                if parent.poll(_POLL_INTERVAL):
                    try:
                        line = parent.recv()
                    except (EOFError, ConnectionError):
                        break
                    if isinstance(line, bytes):
                        line = line.decode("utf-8")
                    if not isinstance(line, str):
                        continue
                    incoming = Message.from_json(line)
                    if self.on_message is not None:
                        self.on_message(incoming)
                    if incoming.type == "Hello":
                        sandbox_status["spawn_ms"] = (time.monotonic() - started) * 1000
                    elif incoming.type == "Caps":
                        caps = incoming.payload.get("status", {})
                        if isinstance(caps, dict):
                            sandbox_status.update(caps)
                    elif incoming.type == "Result":
                        raw_metrics = incoming.payload.get("metrics")
                        metrics = dict(raw_metrics) if isinstance(raw_metrics, dict) else {}
                        metrics.update(sandbox_status)
                        raw_error = incoming.payload.get("error")
                        error = (
                            {str(key): str(value) for key, value in raw_error.items()}
                            if isinstance(raw_error, dict)
                            else None
                        )
                        result = ScriptResult(
                            ok=bool(incoming.payload.get("ok", False)),
                            value=incoming.payload.get("value"),
                            error=error,
                            metrics=metrics,
                        )
                    elif incoming.type == "Error":
                        error = {
                            "code": str(incoming.payload.get("code", "CM-E703")),
                            "message": str(incoming.payload.get("message", "child error")),
                        }
                if not process.is_alive() and not parent.poll():
                    break
            if result is None and error is None and time.monotonic() >= deadline:
                timed_out = True
                parent.send(message("Cancel", reason="deadline").to_json())
                _terminate(process, signal.SIGTERM)
                process.join(0.5)
                if process.is_alive():
                    _terminate(process, signal.SIGKILL)
                error = {"code": "CM-E602", "message": "child deadline exceeded"}
            else:
                _terminate(process, signal.SIGTERM)
                process.join(0.5)
                if process.is_alive():
                    _terminate(process, signal.SIGKILL)
                if result is None and error is None:
                    error = {
                        "code": "CM-E703",
                        "message": f"child exited with status {process.exitcode}",
                    }
        finally:
            _terminate(process, signal.SIGTERM)
            process.join(0.5)
            if process.is_alive():
                _terminate(process, signal.SIGKILL)
            parent.close()
            process.join(0.5)
        if result is not None:
            return result
        assert error is not None
        return ScriptResult(
            ok=False,
            error=error,
            metrics={"timed_out": timed_out, **sandbox_status},
        )
