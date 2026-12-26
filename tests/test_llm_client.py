"""Observable Ollama client behavior: ask, streaming, pull, chat, and registry."""

from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import subprocess
import sys
import threading
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest

from cmodel._llm.client import ensure_no_proxy
from cmodel._llm.streaming import StreamChunk, StreamMetrics, coalesce
from cmodel._llm.stub.server import StubConfig, StubOllamaServer
from cmodel.cli.commands.ask import _collect

from .conftest import cml_env, run_cml

ROOT = Path(__file__).resolve().parent.parent
METRIC_RE = re.compile(
    r"^\[(\d+|n/a) tok \| (\d+\.\d+|n/a) tok/s \| "
    r"ttft (\d+\.\d+|n/a)s \| total (\d+\.\d+|n/a)s\]$"
)


def wait_for_path(server: StubOllamaServer, path: str, timeout: float = 5) -> None:
    """Wait until the stub observes a request path."""
    paused = threading.Event()
    for _ in range(int(timeout / 0.005)):
        if path in server.request_paths:
            break
        paused.wait(0.005)
    assert path in server.request_paths


async def chunks(*items: tuple[str, float, dict[str, object]]) -> AsyncIterator[StreamChunk]:
    """Yield chunks with optional delays."""
    for text, delay, meta in items:
        await asyncio.sleep(delay)
        yield StreamChunk(text=text, meta=meta)


def test_ask_streams_chunks(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    create = stub_server
    server = create(StubConfig(chat_chunks=("Hel", "lo")))
    plain = run_cml(config_path, cml_env(env, server), "ask", "hi", "--no-stream")
    assert plain.returncode == 0
    assert "Hello" in plain.stdout
    assert METRIC_RE.match(plain.stderr.strip())
    quiet = run_cml(config_path, cml_env(env, server), "ask", "hi", "--stream", "--quiet")
    assert quiet.returncode == 0
    assert "Hello" in quiet.stdout
    assert quiet.stderr == ""


def test_ask_consumes_delayed_stream_and_records_metrics(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    server = stub_server(
        StubConfig(chat_chunks=("one", " two", " three", " four", " five"), chat_delay_ms=50)
    )
    result = run_cml(config_path, cml_env(env, server), "ask", "hi", "--stream")
    assert result.returncode == 0
    assert result.stdout.strip() == "one two three four five"
    assert re.search(r"^\[5 tok \| 50\.0 tok/s \|", result.stderr)


def test_ask_returns_json_and_exit_codes(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    create = stub_server
    server = create(StubConfig(chat_chunks=("ok",)))
    result = run_cml(config_path, cml_env(env, server), "--json", "ask", "hi", "--quiet")
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["data"]["text"] == "ok"

    missing = run_cml(
        config_path, cml_env(env, server), "ask", "hi", "--model", "missing", "--quiet"
    )
    assert missing.returncode == 2
    assert "CML-LLM-002" in missing.stderr

    down_env = {**env, "CML_OLLAMA_HOST": "http://127.0.0.1:1", "CML_CORE_TIMEOUT_S": "1"}
    down = run_cml(config_path, down_env, "ask", "hi", "--quiet")
    assert down.returncode == 3
    assert "CML-LLM-001" in down.stderr

    usage = run_cml(config_path, env, "ask")
    assert usage.returncode == 1


def test_structured_output_retries_invalid_json(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
    tmp_path: Path,
) -> None:
    create = stub_server
    schema = tmp_path / "schema.json"
    schema.write_text(
        json.dumps(
            {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}
        ),
        encoding="utf-8",
    )
    server = create(StubConfig(bad_json=True))
    result = run_cml(
        config_path,
        cml_env(env, server),
        "ask",
        "hi",
        "--json-schema",
        str(schema),
        "--quiet",
    )
    assert result.returncode == 0
    assert json.loads(result.stdout.strip()) == {"ok": True}
    assert server.chat_calls == 2

    failed = create(StubConfig(bad_json=True, valid_json_after=10))
    result = run_cml(
        config_path,
        cml_env(env, failed),
        "ask",
        "hi",
        "--json-schema",
        str(schema),
        "--quiet",
    )
    assert result.returncode == 4
    assert "CML-LLM-004" in result.stderr
    assert failed.chat_calls == 2


def test_sigint_cancels_stream(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    create = stub_server
    server = create(StubConfig(chat_delay_ms=600, chat_chunks=("a", "b", "c", "d")))
    process = subprocess.Popen(
        [sys.executable, "-m", "cmodel", "--config", str(config_path), "ask", "hi", "--stream"],
        cwd=ROOT,
        env=cml_env(env, server),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wait_for_path(server, "/api/chat")
    process.send_signal(signal.SIGINT)
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 130
    assert "Traceback" not in stdout + stderr
    assert server.disconnects >= 1


def test_pull_reports_determinate_and_indeterminate_progress(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    create = stub_server
    determinate = create(StubConfig(pull_total=100, pull_steps=8))
    result = run_cml(config_path, cml_env(env, determinate), "pull", "qwen3:1.7b")
    assert result.returncode == 0
    assert result.stdout.count("pull: ") == 1
    assert " in " in result.stdout
    assert "\x1b[" not in result.stdout

    indeterminate = create(StubConfig(pull_total=None, pull_steps=8))
    result = run_cml(config_path, cml_env(env, indeterminate), "pull", "qwen3:1.7b")
    assert result.returncode == 0
    assert result.stdout.startswith("pull: ")
    assert result.stdout.count("pull: ") == 1


def test_sigint_cancels_pull(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    create = stub_server
    server = create(StubConfig(pull_total=100, pull_steps=60))
    process = subprocess.Popen(
        [sys.executable, "-m", "cmodel", "--config", str(config_path), "pull", "qwen3:1.7b"],
        cwd=ROOT,
        env=cml_env(env, server),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wait_for_path(server, "/api/pull")
    process.send_signal(signal.SIGINT)
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 130
    assert "Traceback" not in stdout + stderr
    assert server.disconnects >= 1


def test_chat_commands_and_interrupts(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    create = stub_server
    commands = run_cml(
        config_path,
        env,
        "chat",
        input_text="/help\n/model qwen3:1.7b\n/system be brief\n/clear\n/exit\n",
    )
    assert commands.returncode == 0
    assert "Commands:" in commands.stdout
    assert "model: qwen3:1.7b" in commands.stdout
    assert "conversation cleared" in commands.stdout

    end_of_input = run_cml(config_path, env, "chat", input_text="")
    assert end_of_input.returncode == 0

    server = create(StubConfig(chat_delay_ms=500, chat_chunks=("a",) * 5))
    process = subprocess.Popen(
        [sys.executable, "-m", "cmodel", "--config", str(config_path), "chat"],
        cwd=ROOT,
        env=cml_env(env, server),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdin is not None
    process.stdin.write("hi\n")
    process.stdin.flush()
    wait_for_path(server, "/api/chat")
    process.send_signal(signal.SIGINT)
    process.stdin.write("/exit\n")
    process.stdin.flush()
    stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 0
    assert "Traceback" not in stdout + stderr


def test_model_registry_commands(
    stub_server: Callable[[StubConfig | None], StubOllamaServer],
    env: dict[str, str],
    config_path: Path,
) -> None:
    create = stub_server
    server = create()
    registry_env = cml_env(env, server)
    listed = run_cml(config_path, registry_env, "--plain", "models", "list")
    assert listed.returncode == 0
    assert "qwen3:1.7b" in listed.stdout
    shown = run_cml(config_path, registry_env, "--plain", "models", "show", "qwen3:1.7b")
    assert shown.returncode == 0
    assert "THINKING" in shown.stdout and "yes" in shown.stdout
    running = run_cml(config_path, registry_env, "--plain", "ps")
    assert running.returncode == 0
    assert "qwen3:1.7b" in running.stdout
    removed = run_cml(config_path, registry_env, "--plain", "rm", "qwen3:1.7b")
    assert removed.returncode == 0
    copied = run_cml(config_path, registry_env, "--plain", "models", "copy", "a", "b")
    assert copied.returncode == 0

    no_thinking = create(StubConfig(capabilities=("completion",)))
    result = run_cml(
        config_path, cml_env(env, no_thinking), "--plain", "model", "show", "qwen3:1.7b"
    )
    assert result.returncode == 0
    assert "no" in result.stdout


def test_no_proxy_includes_loopback_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", "example.com")
    monkeypatch.delenv("no_proxy", raising=False)
    ensure_no_proxy()
    assert os.environ["NO_PROXY"] == "example.com,localhost,127.0.0.1,::1"

    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.setenv("no_proxy", "localhost,example.org")
    ensure_no_proxy()
    assert "example.org" in os.environ["NO_PROXY"]
    assert "127.0.0.1" in os.environ["NO_PROXY"]
    first = os.environ["NO_PROXY"]
    ensure_no_proxy()
    assert os.environ["NO_PROXY"] == first


@pytest.mark.asyncio
async def test_stream_chunks_flush_in_order() -> None:
    events: list[str] = []
    source = chunks(
        ("a", 0, {}),
        ("b", 0.001, {}),
        ("c", 0.001, {}),
        ("d", 0.001, {}),
        ("e", 0.001, {"eval_count": 5}),
    )
    async for chunk in coalesce(source, interval_ms=33):
        events.append(chunk.text)
    assert "".join(events) == "abcde"
    assert len(events) <= 3
    assert events[0] == "a"
    assert [chunk.text async for chunk in coalesce(chunks())] == []


@pytest.mark.asyncio
async def test_stream_metrics_capture_ttft_and_meta() -> None:
    metrics = StreamMetrics()
    metrics.start()
    await asyncio.sleep(0.01)
    metrics.observe(StreamChunk(text="a"))
    metrics.observe(StreamChunk(text="b", meta={"eval_count": 2, "eval_duration": 100_000_000}))
    assert metrics.ttft_s is not None and metrics.ttft_s >= 0.01
    assert metrics.chars == 2
    assert metrics.tokens == 2
    assert metrics.tokens_per_second == pytest.approx(20.0)
    assert metrics.snapshot()["chunks"] == 2


@pytest.mark.asyncio
async def test_collect_preserves_slow_chunks_and_final_metrics() -> None:
    text, metrics = await _collect(
        chunks(
            ("one", 0, {}),
            (" two", 0.04, {}),
            (" three", 0.04, {}),
            (" four", 0.04, {}),
            (" five", 0.04, {}),
            ("", 0, {"eval_count": 5, "eval_duration": 100_000_000}),
        ),
        stream_output=False,
    )
    assert text == "one two three four five"
    assert metrics.tokens == 5
    assert metrics.tokens_per_second == pytest.approx(50.0)
