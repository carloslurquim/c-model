"""Streaming output widget with coalesced updates."""

from __future__ import annotations

from textual.widgets import Static


class StreamView(Static):
    """Append-only streamed text pane."""

    def clear_pane(self) -> None:
        """Clear the pane."""
        self.update("")

    def append_delta(self, delta: str) -> None:
        """Append one coalesced token batch."""
        current = str(getattr(self, "content", None) or "")
        self.update(current + delta)
