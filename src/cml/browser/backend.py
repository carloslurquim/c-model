"""Browser backend protocol and detection."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Any, Protocol


class BrowserBackend(Protocol):
    """Interface implemented by browser automation backends."""

    def call(self, name: str, args: list[Any]) -> Any:
        """Execute one browser operation."""
        ...


@dataclass(frozen=True, slots=True)
class BrowserStatus:
    """Detected browser executable information."""

    executable: str | None

    @property
    def available(self) -> bool:
        """Return True when a local browser was found."""
        return self.executable is not None


def detect_browser() -> BrowserStatus:
    """Find Chromium or Chrome without bundling either binary."""
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        executable = shutil.which(name)
        if executable:
            return BrowserStatus(executable)
    return BrowserStatus(None)
