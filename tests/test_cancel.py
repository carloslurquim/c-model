"""SIGINT cancellation tests."""

from __future__ import annotations

import signal
import subprocess
import sys
import time
from pathlib import Path

from cml.llm.stub.server import StubConfig, StubOllamaServer

from .conftest import cml_env


def wait_for_path(server: StubOllamaServer, path: str, timeout: float = 5) -> None:
    """Wait until the stub observes a request path."""
    deadline = time.time() + timeout
    while path not in server.request_paths and time.time() < deadline:
        time.sleep(0.005)
    assert path in server.request_paths


def test_sigint_mid_stream(stub_server: object, env: dict[str, str], config_path: Path) -> None:
    create = stub_server
    server: StubOllamaServer = create(
        StubConfig(chat_delay_ms=600, chat_chunks=("a", "b", "c", "d"))
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "cml",
            "--config",
            str(config_path),
            "ask",
            "hi",
            "--stream",
        ],
        cwd=Path(__file__).resolve().parent.parent,
        env=cml_env(env, server),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wait_for_path(server, "/api/chat")
    process.send_signal(signal.SIGINT)
    time.sleep(0.8)
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 130
    assert "Traceback" not in stdout + stderr
    assert server.disconnects >= 1
