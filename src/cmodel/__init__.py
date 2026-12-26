"""C-Model public library; heavy integrations load on first use."""

from __future__ import annotations

__version__ = "0.3.0"

__all__ = ["Chat", "cap", "__version__"]


def __getattr__(name: str):  # type: ignore[no-untyped-def]
    if name == "cap":
        from .capabilities import cap
        return cap
    if name == "Chat":
        from .llm import Chat
        return Chat
    raise AttributeError(name)
