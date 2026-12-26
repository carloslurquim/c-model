"""C-Model public library; heavy integrations load on first use."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .version import release_version, runtime_version

if TYPE_CHECKING:
    from .capabilities import cap
    from .llm import Chat

__version__ = runtime_version()

__all__ = ["Chat", "cap", "__version__", "release_version"]


def __getattr__(name: str) -> object:
    if name == "cap":
        from .capabilities import cap
        return cap
    if name == "Chat":
        from .llm import Chat
        return Chat
    raise AttributeError(name)
