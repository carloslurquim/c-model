"""C-Model public library; heavy integrations load on first use."""

from __future__ import annotations

from .capabilities import cap
from .llm import Chat

__version__ = "0.3.0"

__all__ = ["Chat", "cap", "__version__"]
