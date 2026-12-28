"""Animation and streaming behavior for CLI style helpers."""

from __future__ import annotations

import asyncio
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from rich.console import Console

from cmodel._llm.stub.server import StubConfig, StubOllamaServer
from cmodel.cli import style


def test_blue_theme_and_no_color_output(tmp_path: Path) -> None:
    with (tmp_path / "tty").open("w", encoding="utf-8") as output:
        Console(file=output, force_terminal=True, color_system="truecolor", no_color=False).print(
            style.accent("heading")
        )
    assert "\x1b[38;2;37;99;235m" in (tmp_path / "tty").read_text(encoding="utf-8")
    with (tmp_path / "plain").open("w", encoding="utf-8") as output:
        Console(file=output, force_terminal=False, no_color=True).print(style.accent("heading"))
    assert "\x1b" not in (tmp_path / "plain").read_text(encoding="utf-8")


def test_no_color_environment_disables_ansi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    result = subprocess.run(
        [sys.executable, "-m", "cmodel", "status"],
        capture_output=True,
        text=True,
        check=True,
        env={"PATH": "", "PYTHONPATH": str(Path("src").resolve()), "NO_COLOR": "1"},
    )
    assert "\x1b" not in result.stdout


def test_spinner_is_silent_without_tty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("CML_REDUCED_MOTION", raising=False)
    monkeypatch.setattr(style, "animation_enabled", lambda: False)
    with style.spinner("waiting", lambda: 42) as result:
        assert result == 42


@pytest.mark.parametrize("key", ["NO_COLOR", "CML_REDUCED_MOTION"])
def test_animation_disabled_by_environment(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    monkeypatch.setattr(
        style, "console", lambda **kwargs: type("Console", (), {"is_terminal": True})()
    )
    monkeypatch.setenv(key, "1")
    assert style.animation_enabled() is False


def test_progress_renders_at_most_ten_times_per_second(
    monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    monkeypatch.setattr(style, "animation_enabled", lambda: False)
    with style.progress("pull", 1000, total_bytes=True) as handle:
        for value in range(1000):
            handle.update(value)
        assert handle.completed == 999
        assert handle.rendered == 0
    output = capsys.readouterr().err
    assert output.count("pull: ") == 1


def test_progress_accepts_unknown_totals(monkeypatch: pytest.MonkeyPatch, capsys: object) -> None:
    monkeypatch.setattr(style, "animation_enabled", lambda: False)
    with style.progress("pull", total_bytes=True) as handle:
        handle.update(1024)
        assert handle.total is None
        handle.update(2048, total=4096)
        assert handle.total == 4096
    output = capsys.readouterr().err
    assert "pull: 2.0 KB (50%)" in output


def test_stream_tokens_returns_full_text_and_metrics() -> None:
    server = StubOllamaServer(StubConfig(chat_chunks=("Hel", "lo")))
    server.start_thread()
    try:
        from cmodel._llm.client import LlmClient

        async def scenario() -> tuple[str, object, list[str]]:
            client = LlmClient(server.host, 5)
            seen: list[str] = []

            async def on_token(text: str) -> None:
                seen.append(text)

            stream = client.chat_stream(
                [{"role": "user", "content": "hi"}], model="qwen3:1.7b", think=False
            )
            text, metrics = await style.stream_tokens(stream, on_token)
            return text, metrics, seen

        text, metrics, seen = asyncio.run(scenario())
        assert text == "Hello"
        assert "".join(seen) == "Hello"
        assert metrics.snapshot()["chars"] == 5
    finally:
        server.stop_thread()


def test_run_spinner_uses_style_module() -> None:
    source = Path("src/cmodel/cli/commands/run.py").read_text(encoding="utf-8")
    assert "style.spinner" in source


def test_spinner_propagates_interrupt_and_runs_no_orphan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(style, "animation_enabled", lambda: False)
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(2)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    def work() -> None:
        child.send_signal(signal.SIGTERM)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt), style.spinner("running", work):
        pass
    assert child.wait(timeout=2) == -signal.SIGTERM


def test_cm_e702_only_in_landlock() -> None:
    result = subprocess.run(
        ["grep", "-RIn", "CM-E702", "src/cmodel/"],
        capture_output=True,
        text=True,
        check=False,
    )
    for line in result.stdout.splitlines():
        assert any(allowed in line for allowed in ("sandbox/landlock.py", "errors.py")), line
