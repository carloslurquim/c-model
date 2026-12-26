"""Pilot smoke checks for TUI screens, palette, streaming, and tasks."""

from __future__ import annotations

import pytest
from textual.widgets import DataTable, Input, OptionList, Static, TabbedContent

from experimental.tui.app import CmlApp
from experimental.tui.theme import TOKENS, reduced_motion
from experimental.tui.widgets.header import HeaderBar
from experimental.tui.widgets.palette import Palette, fuzzy_match
from experimental.tui.widgets.stream import StreamView


def _content(widget: object) -> object:
    """Return widget text across Textual versions."""
    return getattr(widget, "content", None) or getattr(widget, "_renderable", "")


def test_theme_and_reduced_motion() -> None:
    assert TOKENS["bg"] == "#0B0F14"
    assert TOKENS["accent"] == "#2DD4BF"
    assert len(TOKENS) == 11
    assert reduced_motion({"CML_REDUCED_MOTION": "1"})
    assert reduced_motion({"NO_COLOR": "1"})
    assert not reduced_motion({})


def test_palette_search_matches_commands() -> None:
    assert fuzzy_match("tsk", "Tasks")
    assert not fuzzy_match("zzz", "Tasks")


@pytest.mark.asyncio
async def test_home_screen_and_both_palettes() -> None:
    app = CmlApp(env={"CML_ASCII": "1"})
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.banner() == "C-MODEL"
        assert _content(app.query_one("#banner", Static)) == "C-MODEL"

        await pilot.press("ctrl+p")
        await pilot.pause()
        assert "Palette" in type(app.screen).__name__
        await pilot.press("escape")
        await pilot.pause()

        await pilot.press("ctrl+k")
        await pilot.pause()
        assert isinstance(app.screen, Palette)
        await pilot.press("t", "a", "s", "k", "s")
        await pilot.pause()
        options = app.screen.query_one("#palette-options", OptionList)
        assert options.option_count >= 1
        await pilot.press("enter")
        await pilot.pause()
        assert app.query_one("#panes", TabbedContent).active == "tasks"
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, Palette)


@pytest.mark.asyncio
async def test_chat_streams_tokens_into_pane() -> None:
    app = CmlApp(env={"CML_ASCII": "1"})
    async with app.run_test() as pilot:
        await pilot.pause()
        output = app.query_one("#chat-output", StreamView)

        async def chunks():
            for value in ("a", "b"):
                yield type("Chunk", (), {"text": value})()

        await app.stream_chat(chunks())
        await pilot.pause()
        assert _content(output) == "ab"
        assert app.query_one("#chat-input", Input).placeholder == "Message"


@pytest.mark.asyncio
async def test_tasks_screen_shows_runs_and_logs() -> None:
    app = CmlApp(env={"CML_ASCII": "1"})
    async with app.run_test() as pilot:
        await pilot.pause()
        app.update_tasks([{"id": "1", "name": "nightly-report", "state": "ok"}])
        await pilot.pause()
        table = app.query_one("#task-table", DataTable)
        assert table.row_count == 1
        assert app.query_one("#task-logs", Static) is not None


@pytest.mark.asyncio
async def test_models_scripts_and_settings_screens() -> None:
    app = CmlApp(env={"CML_ASCII": "1", "CML_EXPERIMENT_AGENT_LOOP": "1"})
    async with app.run_test() as pilot:
        await pilot.pause()
        models = app.query_one("#model-list", OptionList)
        assert models.option_count == 1
        assert "capabilities" in str(_content(app.query_one("#model-capabilities", Static)))
        assert _content(app.query_one("#script-diagnostics", Static)) == (
            "Enter a .cm path to run it"
        )
        app.run_script("")
        assert "CM-E201" in str(_content(app.query_one("#script-diagnostics", Static)))
        settings = app.settings_text()
        assert "agent_loop=1" in settings
        assert "reduced_motion=False" in settings


@pytest.mark.asyncio
async def test_reduced_motion_disables_animation() -> None:
    app = CmlApp(env={"CML_REDUCED_MOTION": "1"})
    assert app.motion is False
    assert "reduced_motion=True" in app.settings_text()


@pytest.mark.asyncio
async def test_header_reports_model_and_host_placeholders() -> None:
    app = CmlApp(env={"CML_ASCII": "1"}, model="llama3:8b")
    async with app.run_test() as pilot:
        await pilot.pause()
        header = str(_content(app.query_one(HeaderBar)))
        assert "model: llama3:8b" in header
        assert "CPU" in header
        assert "RAM" in header


