"""TUI header and footer widgets."""

from __future__ import annotations

from textual.widgets import Static


class HeaderBar(Static):
    """One-line status header."""

    def __init__(self) -> None:
        """Initialize the header with stable placeholders."""
        super().__init__("cml  model: -  CPU n/a  RAM n/a  [ready]")

    def update_status(self, model: str, cpu: str, ram: str, state: str) -> None:
        """Replace the header text."""
        self.update(f"cml  model: {model}  CPU {cpu}  RAM {ram}  [{state}]")


class FooterBar(Static):
    """One-line keybinding footer."""

    def __init__(self) -> None:
        """Initialize with the documented keybindings."""
        super().__init__("Ctrl+P palette  Ctrl+Q quit  F1 help  Tab pane  status: ready")
