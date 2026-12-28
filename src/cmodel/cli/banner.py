"""Read-only loader for the canonical CLI banner asset."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import TextIO

BANNER_PATH = Path(__file__).resolve().parent.parent / "assets" / "banner.txt"


def banner_text() -> str | None:
    """Return the banner asset, or None when it is missing or unreadable."""
    try:
        return BANNER_PATH.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def print_banner(stream: TextIO | None = None) -> bool:
    """Print the banner compactly when the terminal cannot render the full art."""
    text = banner_text()
    if text is None:
        return False
    output = sys.stdout if stream is None else stream
    encoding = (getattr(output, "encoding", "") or "").lower().replace("-", "").replace("_", "")
    width = shutil.get_terminal_size((80, 24)).columns
    lines = text.splitlines()
    compact = encoding != "utf8" or width < max((len(line) for line in lines), default=0)
    content = [line.strip() for line in lines if line.strip()]
    rendered = content[-1] if compact and content else text.rstrip("\n")
    try:
        if output is sys.stdout:
            from . import style

            if style.color_enabled():
                style.console().print(rendered, style=style.PRIMARY)
                return True
        output.write(rendered + "\n")
    except (OSError, UnicodeError):
        return False
    return True
