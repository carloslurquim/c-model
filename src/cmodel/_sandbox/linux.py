"""Linux kernel, ABI, and locale detection."""

from __future__ import annotations

import locale
import os
import platform
import sys
from ctypes import CDLL, c_int, c_long, get_errno
from typing import Any

from ..errors import CmError

_LANDLOCK_CREATE_RULESET = 444
_LANDLOCK_CREATE_RULESET_VERSION = 1


def landlock_abi() -> int | None:
    """Return the available Landlock ABI version, or None when unsupported."""
    from ctypes import CDLL, c_long, c_void_p

    try:
        libc = CDLL(None, use_errno=True)
        syscall = libc.syscall
        syscall.restype = c_long
        syscall.argtypes = (c_long, c_void_p, c_long, c_long)
        version = syscall(_LANDLOCK_CREATE_RULESET, None, 0, _LANDLOCK_CREATE_RULESET_VERSION)
    except (AttributeError, OSError):
        return None
    return int(version) if version >= 0 else None


def set_no_new_privs() -> None:
    """Set PR_SET_NO_NEW_PRIVS before any sandbox restriction."""
    libc = CDLL(None, use_errno=True)
    prctl = libc.prctl
    prctl.restype = c_int
    prctl.argtypes = (c_int, c_long, c_long, c_long, c_long)
    if prctl(38, 1, 0, 0, 0) != 0:
        raise CmError("CM-E704", f"prctl no_new_privs failed: errno {get_errno()}")


def _write_map(path: str, content: str) -> None:
    with open(path, "w", encoding="ascii") as stream:
        stream.write(content)


def pid_namespace_capable() -> bool:
    """Return True when private user/PID namespaces can be created."""
    flags = getattr(os, "CLONE_NEWUSER", 0) | getattr(os, "CLONE_NEWPID", 0)
    return sys.platform == "linux" and bool(flags) and hasattr(os, "unshare")


def enter_pid_namespace(
    *, strict: bool = False, report_pid: Any | None = None
) -> dict[str, object]:
    """Enter a private user/PID namespace as PID 1.

    The caller must be single-threaded. `CLONE_NEWPID` only isolates future
    children, so one child fork is required before restrictions are applied.
    """
    flags = getattr(os, "CLONE_NEWUSER", 0) | getattr(os, "CLONE_NEWPID", 0)
    if not pid_namespace_capable():
        if strict:
            raise CmError("CM-E709", "private PID namespace isolation is unavailable")
        return {"pid_namespace": "unavailable", "reason": "kernel or platform unsupported"}
    outside_uid = os.getuid()
    outside_gid = os.getgid()
    try:
        os.unshare(flags)
        _write_map("/proc/self/setgroups", "deny\n")
        _write_map("/proc/self/uid_map", f"0 {outside_uid} 1\n")
        _write_map("/proc/self/gid_map", f"0 {outside_gid} 1\n")
        pid = os.fork()
        if pid > 0:
            if report_pid is not None:
                report_pid.send(pid)
                report_pid.close()
            _, status = os.waitpid(pid, 0)
            code = os.waitstatus_to_exitcode(status)
            os._exit(128 - code if code < 0 else code)
        if report_pid is not None:
            report_pid.close()
    except (AttributeError, OSError, ValueError) as exc:
        if strict:
            raise CmError("CM-E709", f"private PID namespace isolation failed: {exc}") from exc
        return {"pid_namespace": "unavailable", "reason": str(exc)}
    return {
        "pid_namespace": "active",
        "uid_inside": 0,
        "uid_outside": outside_uid,
        "pid_inside": 1,
    }


def kernel_release() -> str:
    """Return the running kernel release."""
    return platform.release()


def locale_encoding() -> str:
    """Return the preferred terminal encoding."""
    return locale.getpreferredencoding(False)


def host_status() -> dict[str, object]:
    """Return the sandbox facts reported by doctor and audit records."""
    return {
        "kernel": kernel_release(),
        "landlock_abi": landlock_abi(),
        "locale": locale_encoding(),
    }
