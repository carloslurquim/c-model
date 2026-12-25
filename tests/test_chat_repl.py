"""Chat REPL tests."""

from __future__ import annotations

import signal
import subprocess
import sys
import time
from pathlib import Path

from cml.cli.commands.chat import append_history
from cml.llm.stub.server import StubConfig, StubOllamaServer

from .conftest import cml_env, run_cml


def test_slash_commands_and_exit(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(
        config_path,
        env,
        "chat",
        input_text="/help\n/model qwen3:1.7b\n/system be brief\n/clear\n/exit\n",
    )
    assert result.returncode == 0
    assert "Commands:" in result.stdout
    assert "model: qwen3:1.7b" in result.stdout
    assert "conversation cleared" in result.stdout


def test_ctrl_d_exits_zero(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "chat", input_text="")
    assert result.returncode == 0


def test_ctrl_during_generation_keeps_repl(
    stub_server: object, env: dict[str, str], config_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(chat_delay_ms=500, chat_chunks=("a",) * 5))
    process = subprocess.Popen(
        [sys.executable, "-m", "cml", "--config", str(config_path), "chat"],
        cwd=Path(__file__).resolve().parent.parent,
        env=cml_env(env, server),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdin is not None
    process.stdin.write("hi\n")
    process.stdin.flush()
    deadline = time.time() + 5
    while "/api/chat" not in server.request_paths and time.time() < deadline:
        time.sleep(0.005)
    assert "/api/chat" in server.request_paths
    process.send_signal(signal.SIGINT)
    time.sleep(0.05)
    process.stdin.write("/exit\n")
    process.stdin.flush()
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 0
    assert "Traceback" not in stdout + stderr


def test_history_bounded_to_500(tmp_path: Path) -> None:
    path = tmp_path / "chat_history"
    append_history(path, [f"line-{index}" for index in range(600)])
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 500
    assert lines[0] == "line-100"
