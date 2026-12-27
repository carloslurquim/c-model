"""Landlock syscall wrapper with ABI-aware filesystem and network rules."""

from __future__ import annotations

import ctypes
import os
import sys
import sysconfig
from collections.abc import Callable, Sequence
from ctypes import c_int, c_long, c_size_t, c_uint64, c_void_p
from pathlib import Path
from typing import Any

from ..errors import CmError
from .linux import landlock_abi
from .policy import CapabilitySet, _roots
from .seccomp import apply as apply_seccomp

_CREATE = 444
_ADD_RULE = 445
_RESTRICT = 446
_PATH_BENEATH = 1
_NET_PORT = 2

_EXECUTE = 1 << 0
_WRITE_FILE = 1 << 1
_READ_FILE = 1 << 2
_READ_DIR = 1 << 3
_REMOVE_DIR = 1 << 4
_REMOVE_FILE = 1 << 5
_MAKE_CHAR = 1 << 6
_MAKE_DIR = 1 << 7
_MAKE_REG = 1 << 8
_MAKE_SOCK = 1 << 9
_MAKE_FIFO = 1 << 10
_MAKE_BLK = 1 << 11
_MAKE_SYM = 1 << 12
_REFER = 1 << 13
_TRUNCATE = 1 << 14
_IOCTL_DEV = 1 << 15
_RESOLVE_UNIX = 1 << 16
_BIND_TCP = 1 << 0
_CONNECT_TCP = 1 << 1

_FS_MASKS = {
    1: 0xFFF,
    2: 0xFFF | _REFER,
    3: 0xFFF | _REFER | _TRUNCATE,
    4: 0xFFF | _REFER | _TRUNCATE | _IOCTL_DEV,
}
_FS_MASKS[6] = _FS_MASKS[4] | _RESOLVE_UNIX
_READ_ACCESS = _EXECUTE | _READ_FILE | _READ_DIR
_TRAVERSE_ACCESS = _EXECUTE | _READ_DIR
_WRITE_ACCESS = (
    _WRITE_FILE
    | _REMOVE_DIR
    | _REMOVE_FILE
    | _MAKE_CHAR
    | _MAKE_DIR
    | _MAKE_REG
    | _MAKE_SOCK
    | _MAKE_FIFO
    | _MAKE_BLK
    | _TRUNCATE
    | _REFER
    | _MAKE_SYM
    | _TRAVERSE_ACCESS
)
_EXEC_ACCESS = _EXECUTE | _READ_FILE | _READ_DIR


class _RulesetAttr(ctypes.Structure):
    """Landlock ruleset attributes for ABI 4 and newer."""

    _fields_ = [
        ("handled_access_fs", c_uint64),
        ("handled_access_net", c_uint64),
        ("scoped", c_uint64),
        ("quiet_access_fs", c_uint64),
        ("quiet_access_net", c_uint64),
        ("quiet_scoped", c_uint64),
    ]


class _RulesetAttrFs(ctypes.Structure):
    """Landlock ruleset attributes for ABIs without network rules."""

    _fields_ = [("handled_access_fs", c_uint64)]


class _PathBeneathAttr(ctypes.Structure):
    """A Landlock path-beneath rule."""

    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("allowed_access", c_uint64), ("parent_fd", c_int)]


class _NetPortAttr(ctypes.Structure):
    """A Landlock TCP port rule."""

    _fields_ = [("allowed_access", c_uint64), ("port", c_uint64)]


def _syscall(number: int, *args: Any) -> int:
    """Invoke a raw Linux syscall and return a negative errno on failure."""
    libc = ctypes.CDLL(None, use_errno=True)
    syscall = libc.syscall
    syscall.restype = c_long
    syscall.argtypes = (c_long, c_void_p, c_size_t, c_int)
    if number == _ADD_RULE:
        syscall.argtypes = (c_long, c_int, c_int, c_void_p, c_int)
    elif number == _RESTRICT:
        syscall.argtypes = (c_long, c_int)
    return int(syscall(number, *args))


def _runtime_roots() -> tuple[Path, ...]:
    """Return directories holding the interpreter and its standard library."""
    candidates: set[Path] = set()
    names = ("stdlib", "platstdlib", "purelib", "platlib", "scripts", "data")
    paths = sysconfig.get_paths()
    for name in names:
        value = paths.get(name)
        if isinstance(value, str):
            candidates.add(Path(value))
    for value in (sys.prefix, sys.base_prefix, getattr(sys, "_MEIPASS", None)):
        if isinstance(value, str):
            candidates.add(Path(value))
    candidates.update((Path("/lib"), Path("/lib64"), Path("/usr/lib"), Path("/usr/lib64")))
    package = globals().get("__file__")
    if isinstance(package, str):
        candidates.add(Path(package).resolve().parent.parent)
    candidates.add(Path(sys.executable).parent)
    roots = {path.resolve(strict=False) for path in candidates if path.exists()}
    return tuple(sorted(roots))


def _write_roots(policy: CapabilitySet, script_dir: Path) -> tuple[Path, ...]:
    """Create declared write roots before restrictions are applied."""
    paths: set[Path] = set()
    for root in _roots(policy.fs_write, script_dir):
        root.mkdir(parents=True, exist_ok=True)
        paths.add(root)
    return tuple(sorted(paths))


def _add_path(ruleset_fd: int, path: Path, access: int, handled: int) -> bool:
    """Add one path rule, returning True on success."""
    allowed = access & handled
    if allowed == 0 or not path.exists():
        return False
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        attr = _PathBeneathAttr(allowed, fd)
        return _syscall(_ADD_RULE, ruleset_fd, _PATH_BENEATH, ctypes.byref(attr), 0) >= 0
    finally:
        os.close(fd)


def _host_paths(extra_exec: Sequence[Path]) -> tuple[Path, ...]:
    """Return parent directories for executables that must remain runnable."""
    paths: set[Path] = set()
    for path in extra_exec:
        candidate = path if path.is_dir() else path.parent
        if candidate.exists():
            paths.add(candidate.resolve(strict=False))
    return tuple(sorted(paths))


def _ancestors(paths: set[Path]) -> set[Path]:
    """Return parent directories that must be traversable to reach paths."""
    parents: set[Path] = set()
    for path in paths:
        for parent in path.parents:
            if str(parent) == "/":
                break
            parents.add(parent)
    return parents


def _ruleset_attr_size(abi: int) -> int:
    """Return the kernel structure size for the detected ABI."""
    if abi >= 10:
        return 48
    if abi >= 4:
        return 16
    return 8


def probe_rules() -> dict[str, Any]:
    """Probe ruleset creation and a path rule without restricting the caller."""
    abi = landlock_abi()
    result: dict[str, Any] = {"abi": abi, "status": "unavailable", "reason": "no abi"}
    if abi is None or abi < 1:
        return result
    handled = _FS_MASKS.get(abi, _FS_MASKS[6] if abi >= 6 else _FS_MASKS[1])
    attr: Any = _RulesetAttr(handled, 0) if abi >= 4 else _RulesetAttrFs(handled)
    ruleset_fd = _syscall(_CREATE, ctypes.byref(attr), _ruleset_attr_size(abi), 0)
    if ruleset_fd < 0:
        result.update(status="degraded", reason=f"create errno {-ruleset_fd}")
        return result
    try:
        if _add_path(ruleset_fd, Path.cwd(), _TRAVERSE_ACCESS, handled):
            result.update(status="active", reason="ok")
        else:
            result["reason"] = "EINVAL"
    finally:
        os.close(ruleset_fd)
    return result


def _fail(
    status: dict[str, Any], message: str, *, strict: bool, code: str = "CM-E701"
) -> dict[str, Any]:
    """Raise in strict mode and otherwise return a degraded status."""
    if strict:
        raise CmError(code, message)
    status["degraded"] = True
    return status


def apply(
    policy: CapabilitySet,
    *,
    script_dir: Path,
    cwd: Path,
    strict: bool = False,
    mode: str = "auto",
    extra_exec: Sequence[Path] = (),
    state_db: Path | None = None,
    probe: Callable[[], dict[str, Any]] = probe_rules,
) -> dict[str, Any]:
    """Restrict the current process and return the enforcement status."""
    if mode == "off":
        status: dict[str, Any] = {
            "landlock": "disabled",
            "reason": "landlock disabled by configuration",
            "mode": mode,
            "degraded": False,
            "seccomp": apply_seccomp(),
        }
        if strict:
            raise CmError("CM-E701", status["reason"])
        return status
    probed = probe()
    abi = probed.get("abi")
    reason = str(probed.get("reason", ""))
    status = {
        "landlock_abi": abi,
        "mode": mode,
        "degraded": probed.get("status") != "active",
        "landlock": str(probed.get("status", "unavailable")),
        "reason": reason,
        "seccomp": apply_seccomp(),
    }
    if probed.get("status") == "degraded":
        return _fail(
            status,
            f"landlock ruleset rejected: {reason}",
            strict=strict,
            code="CM-E702",
        )
    if abi is None or abi < 1:
        status["landlock"] = "unavailable"
        if not policy.net and policy.exec:
            raise CmError("CM-E701", "cannot guarantee no-network with exec")
        return _fail(status, "landlock unavailable", strict=strict, code="CM-E702")
    if isinstance(policy.net, tuple) and policy.net:
        status["landlock"] = "degraded"
        status["reason"] = "hostname network rules are unsupported by Landlock"
        status["network"] = "unsupported"
        return _fail(status, status["reason"], strict=strict, code="CM-E702")
    if not policy.net and abi < 4:
        status["landlock"] = "degraded"
        status["reason"] = "network denial requires Landlock ABI 4"
        status["network"] = "unsupported"
        return _fail(status, status["reason"], strict=strict, code="CM-E702")

    handled = _FS_MASKS.get(abi, _FS_MASKS[6] if abi >= 6 else _FS_MASKS[1])
    handled_net = 0
    if not policy.net and abi >= 4:
        handled_net = _BIND_TCP | _CONNECT_TCP
    status["network"] = "denied" if handled_net else "unrestricted"
    attr: Any = _RulesetAttr(handled, handled_net) if abi >= 4 else _RulesetAttrFs(handled)
    ruleset_fd = _syscall(_CREATE, ctypes.byref(attr), _ruleset_attr_size(abi), 0)
    if ruleset_fd < 0:
        status["landlock"] = "degraded"
        status["reason"] = f"create errno {-ruleset_fd}"
        return _fail(
            status,
            f"landlock ruleset rejected: errno {-ruleset_fd}",
            strict=strict,
            code="CM-E702",
        )
    try:
        read_roots = set(_roots(policy.fs_read, script_dir))
        write_roots = set(_write_roots(policy, script_dir))
        exec_roots = set(_host_paths(extra_exec))
        if policy.store and state_db is not None:
            write_roots.add(state_db.resolve(strict=False).parent)
        rule_paths: dict[Path, int] = {}
        for root in _runtime_roots():
            rule_paths[root] = rule_paths.get(root, 0) | _READ_ACCESS
        for root in read_roots:
            rule_paths[root] = rule_paths.get(root, 0) | _READ_ACCESS
        for root in write_roots:
            rule_paths[root] = rule_paths.get(root, 0) | _WRITE_ACCESS
        for root in exec_roots:
            rule_paths[root] = rule_paths.get(root, 0) | _EXEC_ACCESS
        for root in (script_dir.resolve(strict=False), cwd.resolve(strict=False)):
            rule_paths[root] = rule_paths.get(root, 0) | _READ_ACCESS
        for parent in _ancestors(set(rule_paths)):
            rule_paths[parent] = rule_paths.get(parent, 0) | _TRAVERSE_ACCESS
        added = 0
        failed_paths: list[str] = []
        for path, access in rule_paths.items():
            if _add_path(ruleset_fd, path, access, handled):
                added += 1
            elif access & handled and path.exists():
                failed_paths.append(str(path))
        status["rules"] = added
        if failed_paths:
            status["landlock"] = "degraded"
            status["reason"] = f"path rules rejected: {failed_paths[0]}"
            return _fail(status, status["reason"], strict=strict, code="CM-E702")
        if added == 0:
            status["landlock"] = "degraded"
            status["reason"] = "rules rejected by kernel"
            return _fail(
                status,
                "landlock rules rejected by kernel",
                strict=strict,
                code="CM-E702",
            )
        if _syscall(_RESTRICT, ruleset_fd, 0) < 0:
            status["landlock"] = "degraded"
            status["reason"] = "restrict failed"
            return _fail(status, "landlock restrict failed", strict=strict, code="CM-E702")
    finally:
        os.close(ruleset_fd)
    status["landlock"] = f"active abi {abi}"
    return status
