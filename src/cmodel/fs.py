"""UTF-8 filesystem helpers with scoped path authorization."""

from pathlib import Path

from .capabilities import require_cap


def read_text(path: str | Path) -> str:
    resolved = require_cap("fs_read", str(path))
    assert resolved is not None
    return resolved.read_text(encoding="utf-8")


def write_text(path: str | Path, text: str) -> None:
    resolved = require_cap("fs_write", str(path))
    assert resolved is not None
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(text, encoding="utf-8")


def exists(path: str | Path) -> bool:
    resolved = require_cap("fs_read", str(path))
    return resolved is not None and resolved.exists()


def mkdir_p(path: str | Path) -> Path:
    resolved = require_cap("fs_write", str(path))
    assert resolved is not None
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved
