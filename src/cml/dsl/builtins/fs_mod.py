"""Filesystem builtins with declared-root enforcement."""

from __future__ import annotations

from typing import Any

from ...errors import CmError
from ...sandbox.policy import authorize_fs_read, authorize_fs_write
from . import BuiltinContext


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one fs builtin."""
    if name in {"read_text", "exists", "list_dir", "stat"}:
        path = authorize_fs_read(context.policy, str(args[0]), context.script_dir)
        if name == "read_text":
            text = path.read_text(encoding="utf-8")
            if len(text.encode("utf-8")) > context.limits.max_output_bytes:
                raise CmError("CM-E604", "fs.read_text output exceeds limit")
            return text
        if name == "exists":
            return path.exists()
        if name == "list_dir":
            return sorted(item.name for item in path.iterdir())
        stat = path.stat()
        return {
            "size": float(stat.st_size),
            "mtime": float(stat.st_mtime),
            "is_dir": path.is_dir(),
        }
    if name in {"write_text", "append_text", "mkdir_p"}:
        path = authorize_fs_write(context.policy, str(args[0]), context.script_dir)
        if name == "mkdir_p":
            path.mkdir(parents=True, exist_ok=True)
            return True
        data = str(args[1])
        if len(data.encode("utf-8")) > context.limits.max_output_bytes:
            raise CmError("CM-E604", "fs write exceeds output limit")
        path.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if name == "append_text" else "w"
        path.write_text(data, encoding="utf-8") if mode == "w" else path.open(
            "a", encoding="utf-8"
        ).write(data)
        return True
    raise CmError("CM-E504", f"unknown fs builtin: {name}")
