"""Optional Playwright backend, imported only when explicitly selected."""

from __future__ import annotations

import importlib
from typing import Any

from ..errors import CmError
from .backend import BrowserBackend


class PlaywrightBackend:
    """Optional adapter for a user-installed Playwright package."""

    def call(self, name: str, args: list[Any]) -> Any:
        """Refuse to run when Playwright is not installed separately."""
        try:
            importlib.import_module("playwright")
        except ImportError as exc:
            raise CmError("CM-E504", "playwright is not installed") from exc
        raise CmError("CM-E504", f"playwright operation not implemented: {name}")


def available() -> bool:
    """Return True if Playwright can be imported."""
    try:
        importlib.import_module("playwright")
    except ImportError:
        return False
    return True


_PROTOCOL: type[BrowserBackend] = PlaywrightBackend
