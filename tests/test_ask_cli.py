"""Ask CLI integration tests against the Ollama stub."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

from cml.llm.stub.server import StubConfig, StubOllamaServer

from .conftest import cml_env, run_cml

METRIC_RE = re.compile(
    r"^\[(\d+|n/a) tok \| (\d+\.\d+|n/a) tok/s \| "
    r"ttft (\d+\.\d+|n/a)s \| total (\d+\.\d+|n/a)s\]$"
)


def test_non_stream_output_and_metrics(
    stub_server: object, env: dict[str, str], config_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(chat_chunks=("Hel", "lo")))
    result = run_cml(config_path, cml_env(env, server), "ask", "hi", "--no-stream")
    assert result.returncode == 0
    assert "Hello" in result.stdout
    assert METRIC_RE.match(result.stderr.strip())


def test_stream_output_and_quiet(
    stub_server: object, env: dict[str, str], config_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(chat_chunks=("Hel", "lo")))
    result = run_cml(config_path, cml_env(env, server), "ask", "hi", "--stream", "--quiet")
    assert result.returncode == 0
    assert "Hello" in result.stdout
    assert result.stderr == ""


def test_json_output(stub_server: object, env: dict[str, str], config_path: Path) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(chat_chunks=("ok",)))
    result = run_cml(config_path, cml_env(env, server), "--json", "ask", "hi", "--quiet")
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["data"]["text"] == "ok"


def test_model_missing_exit_code(
    stub_server: object, env: dict[str, str], config_path: Path
) -> None:
    create = stub_server
    server: StubOllamaServer = create()
    result = run_cml(
        config_path, cml_env(env, server), "ask", "hi", "--model", "missing", "--quiet"
    )
    assert result.returncode == 2
    assert "CML-LLM-002" in result.stderr


def test_ollama_down_exit_code(env: dict[str, str], config_path: Path) -> None:
    down_env = {**env, "CML_OLLAMA_HOST": "http://127.0.0.1:1", "CML_CORE_TIMEOUT_S": "1"}
    result = run_cml(config_path, down_env, "ask", "hi", "--quiet")
    assert result.returncode == 3
    assert "CML-LLM-001" in result.stderr


def test_usage_exit_code(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "ask")
    assert result.returncode == 1


def test_first_token_latency(stub_server: object, env: dict[str, str], config_path: Path) -> None:
    create = stub_server
    server: StubOllamaServer = create(StubConfig(chat_delay_ms=120, chat_chunks=("x",)))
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
            "--quiet",
        ],
        cwd=Path(__file__).resolve().parent.parent,
        env=cml_env(env, server),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    deadline = time.time() + 5
    while "/api/chat" not in server.request_paths and time.time() < deadline:
        time.sleep(0.005)
    chat_times = [wall for path, wall in server.request_wall_by_path if path == "/api/chat"]
    assert chat_times
    first_byte = process.stdout.read(1)
    elapsed_ms = (time.time() - chat_times[-1]) * 1000
    process.wait(timeout=5)
    assert first_byte == "x"
    assert 0 <= elapsed_ms <= 500
