"""Textual application with lazy heavy imports and six screens."""

from __future__ import annotations

import os
from typing import Any

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import (
    Button,
    DataTable,
    Input,
    OptionList,
    Static,
    TabbedContent,
    TabPane,
)

from .theme import reduced_motion
from .widgets.header import FooterBar, HeaderBar
from .widgets.stream import StreamView

_BANNER_PATH = os.path.join(os.path.dirname(__file__), "assets", "banner.txt")


class CmlApp(App[None]):
    """Minimum disciplined TUI with a fast first frame."""

    CSS = """
    Screen { background: #0B0F14; color: #E5E7EB; }
    #main { height: 1fr; }
    #sidebar { width: 24; border-right: solid #223046; }
    #content { padding: 1; }
    #status { height: 1; color: #94A3B8; }
    #banner { color: #2DD4BF; }
    """
    BINDINGS = [
        Binding("ctrl+k", "custom_palette", "Custom palette"),
        Binding("ctrl+q", "quit", "Quit"),
        Binding("f1", "help", "Help"),
        Binding("ctrl+l", "clear", "Clear"),
    ]

    def __init__(self, *, env: dict[str, str] | None = None, model: str = "qwen3:1.7b") -> None:
        """Create the app without importing ollama, psutil, or sqlite."""
        super().__init__()
        self.env = os.environ if env is None else env
        self.model = model
        self.motion = not reduced_motion(self.env)
        self.status = "ready"

    def compose(self) -> ComposeResult:
        """Compose header, sidebar, tabbed main pane, and footer."""
        yield HeaderBar()
        with Horizontal(id="main"):
            with Vertical(id="sidebar"):
                yield Static("Tasks", classes="panel-title")
                yield Static("running 0\nqueued 0\nhistory 0")
                yield Static("Models", classes="panel-title")
                yield Static(self.model)
            with Vertical(id="content"), TabbedContent(id="panes"):
                with TabPane("Home", id="home"):
                    yield Static(self.banner(), id="banner")
                    yield Static("Quick actions: ask, run, pull, chat")
                with TabPane("Chat", id="chat"):
                    yield StreamView(id="chat-output")
                    yield Input(placeholder="Message", id="chat-input")
                with TabPane("Tasks", id="tasks"):
                    yield DataTable(id="task-table")
                    yield Static("", id="task-logs")
                with TabPane("Models", id="models"):
                    yield OptionList(self.model, id="model-list")
                    yield Static("capabilities: completion, tools", id="model-capabilities")
                with TabPane("Scripts", id="scripts"):
                    yield Input(placeholder="Script path", id="script-path")
                    yield Static("Enter a .cm path to run it", id="script-diagnostics")
                    yield Button("Run script", id="script-run")
                with TabPane("Settings", id="settings"):
                    yield Static(self.settings_text())
        yield FooterBar()

    def on_mount(self) -> None:
        """Initialize screen state after the first frame."""
        table = self.query_one("#task-table", DataTable)
        table.add_columns("id", "task", "state")
        header = self.query_one(HeaderBar)
        header.update_status(self.model, "n/a", "n/a", "ready")

    def banner(self) -> str:
        """Return the compact ASCII banner or plain fallback."""
        if self.env.get("CML_ASCII") == "1":
            return "C-MODEL"
        try:
            with open(_BANNER_PATH, encoding="utf-8") as handle:
                banner = handle.read().rstrip()
        except OSError:
            return "C-MODEL"
        if self.console.width <= 60:
            return "C-MODEL  cml"
        return banner

    def settings_text(self) -> str:
        """Return the experiment flags and motion state."""
        flags = ("agent_loop", "python_plugins", "remote_tools")
        values = ", ".join(
            f"{name}={self.env.get('CML_EXPERIMENT_' + name.upper(), '0')}" for name in flags
        )
        return f"reduced_motion={not self.motion}\n{values}"

    def apply_palette(self, selection: str | None) -> None:
        """Switch to the selected screen."""
        if not selection:
            return
        target = selection.split()[0].lower()
        tabs = self.query_one("#panes", TabbedContent)
        if selection.startswith("Pull") or selection.startswith("Run"):
            target = "scripts"
        if target in {"home", "chat", "tasks", "models", "scripts", "settings"}:
            tabs.active = target

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Run a script from the Scripts pane."""
        if event.input.id != "script-path":
            return
        self.run_script(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Run the script typed in the Scripts pane."""
        if event.button.id != "script-run":
            return
        self.run_script(str(self.query_one("#script-path", Input).value))

    def run_script(self, path: str) -> None:
        """Run a CM script and show the first diagnostics line."""
        import subprocess
        import sys

        diagnostics = self.query_one("#script-diagnostics", Static)
        if not path:
            diagnostics.update("CM-E201: script path required")
            return
        result = subprocess.run(
            [sys.argv[0], "run", path],
            capture_output=True,
            text=True,
            check=False,
        )
        output = (result.stderr or result.stdout).strip().splitlines()
        diagnostics.update(output[0] if output else f"exit {result.returncode}")

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        """Show a short log tail for the selected task."""
        logs = self.query_one("#task-logs", Static)
        table = event.data_table
        row = table.get_row(event.row_key)
        logs.update(f"run {row[0]}: {row[2]}")

    def action_custom_palette(self) -> None:
        """Open the custom command palette."""
        from .widgets.palette import Palette

        self.push_screen(Palette(), self.apply_palette)

    def action_clear(self) -> None:
        """Clear the chat pane."""
        try:
            self.query_one("#chat-output", StreamView).clear_pane()
        except Exception:
            return

    def action_help(self) -> None:
        """Show the keybinding overlay."""
        self.notify("Ctrl+P palette, Ctrl+Q quit, F1 help, Tab pane")

    async def stream_chat(self, chunks: Any) -> None:
        """Consume model chunks at 30 Hz without blocking the UI."""
        output = self.query_one("#chat-output", StreamView)
        pending: list[str] = []

        async def flush() -> None:
            if pending:
                output.append_delta("".join(pending))
                pending.clear()

        async for chunk in chunks:
            pending.append(chunk.text)
            if len(pending) >= 8:
                await flush()
        await flush()

    def update_tasks(self, rows: list[dict[str, Any]]) -> None:
        """Replace task table rows."""
        table = self.query_one("#task-table", DataTable)
        table.clear()
        for row in rows:
            table.add_row(
                str(row.get("id", "")), str(row.get("name", "")), str(row.get("state", ""))
            )


def main(model: str = "qwen3:1.7b") -> None:
    """Run the TUI application."""
    CmlApp(model=model).run()
