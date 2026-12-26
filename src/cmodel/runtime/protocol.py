"""Strict newline-delimited JSON messages for parent-child IPC."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from .._sandbox.policy import CapabilitySet
from ..config import LimitsConfig

type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]

MESSAGE_TYPES = frozenset(
    {"Hello", "Caps", "Call", "Result", "Log", "Progress", "Cancel", "Done", "Error"}
)


@dataclass(frozen=True, slots=True)
class Message:
    """One IPC envelope with id, type, timestamp, and typed payload."""

    id: str
    type: str
    ts: str
    payload: dict[str, JsonValue] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize the envelope as a single JSON line."""
        return json.dumps(
            {"id": self.id, "type": self.type, "ts": self.ts, **self.payload},
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, line: str) -> Message:
        """Parse and validate one IPC line."""
        raw: object = json.loads(line)
        if not isinstance(raw, Mapping):
            raise ValueError("IPC message must be an object")
        value: dict[str, JsonValue] = {}
        for key, item in raw.items():
            if isinstance(key, str) and (
                isinstance(item, (str, int, float, bool))
                or item is None
                or isinstance(item, (list, dict))
            ):
                value[key] = item
        kind = value.get("type")
        identifier = value.get("id")
        timestamp = value.get("ts")
        if not isinstance(kind, str) or kind not in MESSAGE_TYPES:
            raise ValueError(f"unknown IPC message type: {kind}")
        if not isinstance(identifier, str) or not isinstance(timestamp, str):
            raise ValueError("IPC message id and ts must be strings")
        payload = {key: item for key, item in value.items() if key not in {"id", "type", "ts"}}
        return cls(id=identifier, type=kind, ts=timestamp, payload=payload)


def message(kind: str, **payload: JsonValue) -> Message:
    """Create an IPC message with a fresh id and UTC timestamp."""
    now = datetime.now(UTC).isoformat()
    return Message(id=uuid.uuid4().hex, type=kind, ts=now, payload=payload)


@dataclass(frozen=True, slots=True)
class ScriptRequest:
    """One sandboxed execution request."""

    id: str
    operation: str
    args: list[str]
    policy: CapabilitySet
    limits: LimitsConfig
    script_dir: str
    cwd: str
    timeout_s: float
    strict_sandbox: bool = False
    landlock_mode: str = "auto"
    extra_exec: tuple[str, ...] = ()
    config: dict[str, JsonValue] = field(default_factory=dict)
    state_db: str = ""
    script_hash: str = ""

    def to_object(self) -> dict[str, JsonValue]:
        """Return a JSON-native request payload."""
        limits = asdict(self.limits)
        policy: dict[str, JsonValue] = self.policy.declaration()
        return {
            "id": self.id,
            "operation": self.operation,
            "args": list(self.args),
            "policy": policy,
            "limits": limits,
            "script_dir": self.script_dir,
            "cwd": self.cwd,
            "timeout_s": self.timeout_s,
            "strict_sandbox": self.strict_sandbox,
            "landlock_mode": self.landlock_mode,
            "extra_exec": list(self.extra_exec),
            "config": self.config,
            "state_db": self.state_db,
            "script_hash": self.script_hash,
        }

    @classmethod
    def from_object(cls, value: object) -> ScriptRequest:
        """Rebuild a request from its JSON-native payload."""
        if not isinstance(value, Mapping):
            raise ValueError("ScriptRequest payload must be an object")
        data = dict(value)
        policy = CapabilitySet.from_mapping(data.get("policy") or {})
        limits = LimitsConfig(**(data.get("limits") or {}))
        extra = data.get("extra_exec") or ()
        return cls(
            id=str(data["id"]),
            operation=str(data["operation"]),
            args=[str(item) for item in (list(data.get("args") or []))],
            policy=policy,
            limits=limits,
            script_dir=str(data["script_dir"]),
            cwd=str(data["cwd"]),
            timeout_s=float(data["timeout_s"]),
            strict_sandbox=bool(data.get("strict_sandbox", False)),
            landlock_mode=str(data.get("landlock_mode", "auto")),
            extra_exec=tuple(str(item) for item in extra),
            config=dict(data.get("config") or {}),
            state_db=str(data.get("state_db") or ""),
            script_hash=str(data.get("script_hash") or ""),
        )


@dataclass(frozen=True, slots=True)
class ScriptResult:
    """Result of one sandboxed execution."""

    ok: bool
    value: JsonValue = None
    error: dict[str, str] | None = None
    metrics: dict[str, JsonValue] = field(default_factory=dict)
