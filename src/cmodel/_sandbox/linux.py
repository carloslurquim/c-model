"""Linux kernel, ABI, and locale detection."""

from __future__ import annotations

import locale
import platform
from ctypes import CDLL, c_int, c_long, get_errno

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
