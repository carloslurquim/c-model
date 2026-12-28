"""Capability policy parsing, path authorization, and deny-by-default checks."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..errors import CmError, CmlError

_KEYS = (
    "fs_read",
    "fs_write",
    "net",
    "exec",
    "llm",
    "browser",
    "env_read",
    "store",
    "notify",
    "allow_js",
)


@dataclass(frozen=True, slots=True)
class CapabilitySet:
    """Permissions declared by a script or supplied to the sandbox CLI."""

    fs_read: tuple[str, ...] = ()
    fs_write: tuple[str, ...] = ()
    net: bool | tuple[str, ...] = False
    exec: bool = False
    llm: bool = False
    browser: bool = False
    env_read: tuple[str, ...] = ()
    store: bool = False
    notify: bool = False
    allow_js: bool = False

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> CapabilitySet:
        """Build a policy from validated CM pragma or CLI values."""
        unknown = set(values) - set(_KEYS)
        if unknown:
            raise CmlError("CML-CFG-001", f"unknown capability: {sorted(unknown)[0]}")
        data: dict[str, Any] = {}
        for key in _KEYS:
            if key not in values:
                continue
            value = values[key]
            if key in {"fs_read", "fs_write", "env_read"}:
                if isinstance(value, str):
                    value = (value,)
                if not isinstance(value, Sequence) or any(
                    not isinstance(item, str) for item in value
                ):
                    raise CmlError("CML-CFG-002", f"invalid capability list: {key}")
                data[key] = tuple(value)
            elif key == "net":
                if isinstance(value, str):
                    value = (value,)
                if isinstance(value, Sequence) and not isinstance(value, str):
                    if any(not isinstance(item, str) for item in value):
                        raise CmlError("CML-CFG-002", "invalid net allowlist")
                    data[key] = tuple(value)
                elif isinstance(value, bool):
                    data[key] = value
                else:
                    raise CmlError("CML-CFG-002", "invalid net capability")
            elif not isinstance(value, bool):
                raise CmlError("CML-CFG-002", f"invalid boolean capability: {key}")
            else:
                data[key] = value
        policy = cls(**data)
        if policy.allow_js and not policy.browser:
            raise CmlError("CML-CFG-003", "allow_js requires browser capability")
        return policy

    def with_paths(
        self, *, fs_read: Sequence[str] = (), fs_write: Sequence[str] = ()
    ) -> CapabilitySet:
        """Return a copy with additional path roots."""
        return replace(
            self,
            fs_read=self.fs_read + tuple(fs_read),
            fs_write=self.fs_write + tuple(fs_write),
        )

    def audit(self, script_hash: str) -> dict[str, Any]:
        """Return an audit record without secret values."""
        net: str = "false"
        if self.net is True:
            net = "any"
        elif isinstance(self.net, tuple):
            net = ",".join(self.net)
        return {
            "script_hash": script_hash,
            "fs_read": list(self.fs_read),
            "fs_write": list(self.fs_write),
            "net": net,
            "exec": self.exec,
            "llm": self.llm,
            "browser": self.browser,
            "env_read": list(self.env_read),
            "store": self.store,
            "allow_js": self.allow_js,
        }

    def requires(self, capability: str) -> bool:
        """Return True when the named boolean capability is granted."""
        value = getattr(self, capability, False)
        return value if isinstance(value, bool) else bool(value)

    def declaration(self) -> dict[str, Any]:
        """Return only fields accepted by from_mapping, excluding audit metadata."""
        return {name: getattr(self, name) for name in _KEYS}

    def union(self, other: CapabilitySet) -> CapabilitySet:
        """Return the maximum permissions declared by static scopes."""
        values: dict[str, Any] = {}
        for item in fields(self):
            left = getattr(self, item.name)
            right = getattr(other, item.name)
            if item.name in {"fs_read", "fs_write", "env_read"}:
                values[item.name] = tuple(dict.fromkeys((*left, *right)))
            elif item.name == "net":
                if left is True or right is True:
                    values[item.name] = True
                else:
                    values[item.name] = tuple(dict.fromkeys((*(left or ()), *(right or ()))))
            else:
                values[item.name] = left or right
        return CapabilitySet(**values)

    def intersect(self, other: CapabilitySet, base: Path) -> CapabilitySet:
        """Narrow a nested scope without granting new roots or capabilities."""
        values: dict[str, Any] = {}
        for item in fields(self):
            name = item.name
            left = getattr(self, name)
            right = getattr(other, name)
            if name in {"fs_read", "fs_write", "env_read"}:
                outer = _roots(left, base)
                narrowed: list[str] = []
                for root in _roots(right, base):
                    for parent in outer:
                        if root == parent or root.is_relative_to(parent):
                            narrowed.append(str(root))
                        elif parent.is_relative_to(root):
                            narrowed.append(str(parent))
                values[name] = tuple(dict.fromkeys(narrowed))
            elif name == "net":
                if left is False:
                    values[name] = False
                elif left is True:
                    values[name] = right
                elif right is True:
                    values[name] = left
                elif right is False:
                    values[name] = False
                else:
                    values[name] = tuple(host for host in right if host in left)
            else:
                values[name] = left and right
        return CapabilitySet(**values)


DENY_ALL = CapabilitySet()


def _roots(values: Sequence[str], base: Path) -> tuple[Path, ...]:
    """Canonicalize declared roots relative to the script directory."""
    paths: list[Path] = []
    for value in values:
        path = Path(value)
        if not path.is_absolute():
            path = base / path
        paths.append(path.resolve(strict=False))
    return tuple(paths)


def authorize_fs_read(policy: CapabilitySet, path: str, base: Path) -> Path:
    """Return a canonical readable path or raise CM-E401 before any read."""
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = base / candidate
    resolved = candidate.resolve(strict=False)
    roots = _roots(policy.fs_read, base)
    if not any(resolved.is_relative_to(root) for root in roots):
        note = "allowed roots are [" + ", ".join(policy.fs_read) + "]"
        raise CmError("CM-E401", f"fs read denied for '{path}'", note=note)
    return resolved


def authorize_fs_write(policy: CapabilitySet, path: str, base: Path) -> Path:
    """Return a canonical writable path or raise CM-E401 before any write."""
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = base / candidate
    resolved = candidate.resolve(strict=False)
    roots = _roots(policy.fs_write, base)
    if not any(resolved.is_relative_to(root) for root in roots):
        note = "allowed roots are [" + ", ".join(policy.fs_write) + "]"
        raise CmError("CM-E401", f"fs write denied for '{path}'", note=note)
    return resolved


def authorize_net(policy: CapabilitySet, url: str) -> str:
    """Return the requested host or raise CM-E402 before any request."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() not in {"http", "https"} or not host:
        raise CmError("CM-E402", f"net access denied for '{host or url}'")
    if policy.net is False:
        raise CmError("CM-E402", f"net access denied for '{host or url}'")
    if isinstance(policy.net, tuple):
        allowed = {name.lower() for name in policy.net}
        if host not in allowed:
            raise CmError("CM-E402", f"net host denied for '{host or url}'")
    return host


def authorize_capability(policy: CapabilitySet, capability: str) -> None:
    """Raise the typed capability error when a namespace is disabled."""
    codes = {
        "net": "CM-E402",
        "llm": "CM-E403",
        "exec": "CM-E404",
        "env_read": "CM-E405",
        "browser": "CM-E406",
        "notify": "CM-E406",
        "store": "CM-E407",
    }
    if not policy.requires(capability):
        raise CmError(codes[capability], f"{capability} access denied")
