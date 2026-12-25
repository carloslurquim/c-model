"""Pull progress tests."""

from __future__ import annotations

import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from cml.llm.stub.server import StubConfig, StubOllamaServer

from .conftest import cml_env, run_cml


def wait_for_path(server: StubOllamaServer, path: str, timeout: float = 5) -> None:
    """Wait until the stub observes a request path."""
    deadline = time.time() + timeout
    while path not in server.request_paths and time.time() < deadline:
        time.sleep(0.005)
    assert path in server.request_paths


def test_determinate_progress_to_100(
    stub_server: object, env: dict[str, str], config_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(pull_total=100, pull_steps=8))
    result = run_cml(config_path, cml_env(env, server), "pull", "qwen3:1.7b")
    assert result.returncode == 0
    percents = [int(value) for value in re.findall(r"(\d+)%", result.stdout)]
    assert percents == sorted(percents)
    assert percents[-1] == 100
    assert len(percents) <= 9


def test_indeterminate_progress(
    stub_server: object, env: dict[str, str], config_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(pull_total=None, pull_steps=8))
    result = run_cml(config_path, cml_env(env, server), "pull", "qwen3:1.7b")
    assert result.returncode == 0
    assert "pulling" in result.stdout
    assert "%" not in result.stdout


def test_pull_cancel(stub_server: object, env: dict[str, str], config_path: Path) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(pull_total=100, pull_steps=60))
    process = subprocess.Popen(
        [sys.executable, "-m", "cml", "--config", str(config_path), "pull", "qwen3:1.7b"],
        cwd=Path(__file__).resolve().parent.parent,
        env=cml_env(env, server),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wait_for_path(server, "/api/pull")
    time.sleep(0.1)
    process.send_signal(signal.SIGINT)
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 130
    assert "Traceback" not in stdout + stderr
    assert server.disconnects >= 1
