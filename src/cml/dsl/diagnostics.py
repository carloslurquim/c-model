"""CM diagnostic rendering with source carets."""

from __future__ import annotations

from ..errors import CmlError


def format_diagnostic(error: CmlError, source: str) -> str:
    """Render one typed CM error as a location block."""
    header = f"error[{error.code}]: {error.message}"
    location = error.location
    if location is None:
        return header + (f"\n  note: {error.note}" if error.note else "")
    lines = source.splitlines()
    line = lines[location.line - 1] if 0 <= location.line - 1 < len(lines) else ""
    marker = " " * max(0, location.column - 1) + "^" * max(1, location.span)
    block = (
        f"{location.path}:{location.line}:{location.column}: {header}\n"
        f"{location.line:>3} | {line}\n"
        f"    | {marker}"
    )
    if error.note:
        block += f"\n  note: {error.note}"
    return block
