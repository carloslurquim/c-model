"""CM value model and JSON conversion."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class RecordValue:
    """A nominal CM record instance."""

    name: str
    fields: dict[str, Any]

    def to_object(self) -> dict[str, Any]:
        """Return a JSON-native representation."""
        return {
            "__type__": self.name,
            **{key: to_json(value) for key, value in self.fields.items()},
        }


def to_json(value: Any) -> Any:
    """Convert a CM value to a JSON-native value."""
    if isinstance(value, RecordValue):
        return value.to_object()
    if isinstance(value, list):
        return [to_json(item) for item in value]
    if isinstance(value, dict):
        return {str(key): to_json(item) for key, item in value.items()}
    return value


def from_json(value: Any) -> Any:
    """Convert a JSON value into CM values."""
    if isinstance(value, dict) and isinstance(value.get("__type__"), str):
        return RecordValue(
            str(value["__type__"]),
            {key: from_json(item) for key, item in value.items() if key != "__type__"},
        )
    if isinstance(value, list):
        return [from_json(item) for item in value]
    if isinstance(value, dict):
        return {str(key): from_json(item) for key, item in value.items()}
    return value
