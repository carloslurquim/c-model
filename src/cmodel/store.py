"""JSON values in the existing XDG SQLite store."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

from .capabilities import require_cap

if TYPE_CHECKING:
    from .runtime.store import Store


def _store() -> Store:
    require_cap("store")
    from .paths import resolve_paths
    from .runtime.store import Store

    configured = os.environ.get("CMODEL_STATE_DB") or os.environ.get("CML_STATE_DB")
    path = Path(configured) if configured else resolve_paths(os.environ).state_db
    return Store(path)


def get(key: str) -> object | None:
    store = _store()
    try:
        rows = store.query("SELECT value FROM kv WHERE key = ?", (key,))
        return json.loads(rows[0]["value"]) if rows else None
    finally:
        store.close()


def set(key: str, value: object) -> None:
    store = _store()
    try:
        store.execute(
            "INSERT OR REPLACE INTO kv(key,value,updated_at) VALUES (?,?,0)",
            (key, json.dumps(value)),
        )
    finally:
        store.close()


def delete(key: str) -> bool:
    store = _store()
    try:
        return bool(store.execute("DELETE FROM kv WHERE key = ?", (key,)).rowcount > 0)
    finally:
        store.close()
