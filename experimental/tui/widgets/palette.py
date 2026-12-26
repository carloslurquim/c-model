"""Command palette modal."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList

_COMMANDS = (
    "Home",
    "Chat",
    "Tasks",
    "Models",
    "Scripts",
    "Settings",
    "Pull model",
    "Run script",
)


def fuzzy_match(query: str, value: str) -> bool:
    """Return True when all query characters appear in order."""
    position = 0
    for char in query.lower():
        position = value.lower().find(char, position)
        if position < 0:
            return False
        position += 1
    return True


class Palette(ModalScreen[str]):
    """Fuzzy-searchable command palette."""

    def compose(self) -> ComposeResult:
        """Build the palette input and option list."""
        with Vertical(id="palette"):
            yield Input(placeholder="Search commands", id="palette-input")
            yield OptionList(*_COMMANDS, id="palette-options")

    def on_input_changed(self, event: Input.Changed) -> None:
        """Filter the command list."""
        if event.input.id != "palette-input":
            return
        options = self.query_one("#palette-options", OptionList)
        options.clear_options()
        matches = [item for item in _COMMANDS if fuzzy_match(event.value, item)]
        options.add_options(matches)
        if matches and options.highlighted is None:
            options.highlighted = 0

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Run the first matching command on Enter."""
        options = self.query_one("#palette-options", OptionList)
        if options.option_count:
            index = options.highlighted if options.highlighted is not None else 0
            self.dismiss(str(options.get_option_at_index(index).prompt))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """Dismiss with the selected command."""
        self.dismiss(str(event.option.prompt))

    def on_key(self, event: object) -> None:
        """Escape closes the palette."""
        if getattr(event, "key", "") == "escape":
            self.dismiss("")
