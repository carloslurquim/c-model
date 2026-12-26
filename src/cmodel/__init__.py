"""C-Model public library; heavy integrations load on first use."""

from __future__ import annotations

__all__ = ["Chat", "cap", "__version__", "release_version"]


def __getattr__(name: str) -> object:
    if name == "__version__":
        from .version import runtime_version

        return runtime_version()
    if name == "release_version":
        from .version import release_version

        return release_version
    if name == "cap":
        from .capabilities import cap
        return cap
    if name == "Chat":
        from .llm import Chat
        return Chat
    raise AttributeError(name)
