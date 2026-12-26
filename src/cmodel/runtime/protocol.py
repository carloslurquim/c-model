"""Strict newline-delimited JSON messages for parent-child IPC."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from .._sandbox.policy import CapabilitySet
from ..config import LimitsConfig

MESSAGE_TYPES = frozenset(
    {"Hello", "Caps", "Call", "Result", "Log", "Progress", "Cancel", "Done", "Error"}
)


@dataclass(frozen=True, slots=True)
class Message:
    """One IPC envelope with id, type, timestamp, and typed payload."""

    id: str
    type: str
    ts: str
    payload: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize the envelope as a single JSON line."""
        return json.dumps(
            {"id": self.id, "type": self.type, "ts": self.ts, **self.payload},
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, line: str) -> Message:
        """Parse and validate one IPC line."""
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError("IPC message must be an object")
        kind = value.get("type")
        identifier = value.get("id")
        timestamp = value.get("ts")
        if kind not in MESSAGE_TYPES:
            raise ValueError(f"unknown IPC message type: {kind}")
        if not isinstance(identifier, str) or not isinstance(timestamp, str):
            raise ValueError("IPC message id and ts must be strings")
        payload = {key: item for key, item in value.items() if key not in {"id", "type", "ts"}}
        return cls(id=identifier, type=kind, ts=timestamp, payload=payload)


def message(kind: str, **payload: Any) -> Message:
    """Create an IPC message with a fresh id and UTC timestamp."""
    now = datetime.now(UTC).isoformat()
    return Message(id=uuid.uuid4().hex, type=kind, ts=now, payload=payload)


@dataclass(frozen=True, slots=True)
class ScriptRequest:
    """One sandboxed execution request."""

    id: str
    operation: str
    args: list[Any]
    policy: CapabilitySet
    limits: LimitsConfig
    script_dir: str
    cwd: str
    timeout_s: float
    strict_sandbox: bool = False
    landlock_mode: str = "auto"
    extra_exec: tuple[str, ...] = ()
    config: dict[str, Any] = field(default_factory=dict)
    state_db: str = ""
    script_hash: str = ""

    def to_object(self) -> dict[str, Any]:
        """Return a JSON-native request payload."""
        return asdict(self)

    @classmethod
    def from_object(cls, value: Any) -> ScriptRequest:
        """Rebuild a request from its JSON-native payload."""
        if not isinstance(value, dict):
            raise ValueError("ScriptRequest payload must be an object")
        policy = CapabilitySet.from_mapping(value.get("policy") or {})
        limits = LimitsConfig(**(value.get("limits") or {}))
        extra = value.get("extra_exec") or ()
        return cls(
            id=str(value["id"]),
            operation=str(value["operation"]),
            args=list(value.get("args") or []),
            policy=policy,
            limits=limits,
            script_dir=str(value["script_dir"]),
            cwd=str(value["cwd"]),
            timeout_s=float(value["timeout_s"]),
            strict_sandbox=bool(value.get("strict_sandbox", False)),
            landlock_mode=str(value.get("landlock_mode", "auto")),
            extra_exec=tuple(str(item) for item in extra),
            config=dict(value.get("config") or {}),
            state_db=str(value.get("state_db") or ""),
            script_hash=str(value.get("script_hash") or ""),
        )


@dataclass(frozen=True, slots=True)
class ScriptResult:
    """Result of one sandboxed execution."""

    ok: bool
    value: Any = None
    error: dict[str, str] | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
