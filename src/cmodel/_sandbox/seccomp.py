"""Optional libseccomp hardening through ctypes."""

from __future__ import annotations

import ctypes
import ctypes.util

_ALLOW = 0x7FFF0000
_KILL = 0x00000000
_DANGEROUS = (
    "bpf",
    "kexec_load",
    "keyctl",
    "mount",
    "perf_event_open",
    "ptrace",
    "userfaultfd",
)


def available() -> bool:
    """Return True when libseccomp can be loaded."""
    return ctypes.util.find_library("seccomp") is not None


def apply() -> str:
    """Deny dangerous syscalls when libseccomp is present, without requiring it."""
    name = ctypes.util.find_library("seccomp")
    if name is None:
        return "unavailable"
    lib = ctypes.CDLL(name)
    lib.seccomp_init.argtypes = (ctypes.c_uint32,)
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = (ctypes.c_char_p,)
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = (
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_int,
        ctypes.c_uint,
    )
    lib.seccomp_rule_add.restype = ctypes.c_int
    lib.seccomp_load.argtypes = (ctypes.c_void_p,)
    lib.seccomp_load.restype = ctypes.c_int
    lib.seccomp_release.argtypes = (ctypes.c_void_p,)
    context = lib.seccomp_init(_ALLOW)
    if not context:
        return "init_failed"
    try:
        for syscall_name in _DANGEROUS:
            number = lib.seccomp_syscall_resolve_name(syscall_name.encode("ascii"))
            if number >= 0 and lib.seccomp_rule_add(context, _KILL, number, 0) != 0:
                return "rule_failed"
        if lib.seccomp_load(context) != 0:
            return "load_failed"
        return "active"
    finally:
        lib.seccomp_release(context)
