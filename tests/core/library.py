"""Public cmodel library behavior without live services."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from cmodel import Chat, cap, fs, store
from cmodel.capabilities import current_caps
from cmodel.errors import CmError


def test_light_import_and_filesystem_capabilities(tmp_path: Path) -> None:
    target = tmp_path / "data/report.txt"
    fs.write_text(target, "ok")
    assert fs.read_text(target) == "ok"
    assert fs.exists(target)
    assert fs.mkdir_p(tmp_path / "other").is_dir()

    @cap(fs_read=[tmp_path], fs_write=[tmp_path / "data"])
    def scoped() -> str:
        assert current_caps() is not None
        return fs.read_text(target)

    assert scoped() == "ok"
    assert current_caps() is None

    @cap(fs_read=[tmp_path / "other"])
    def denied() -> str:
        return fs.read_text(target)

    with pytest.raises(CmError) as raised:
        denied()
    assert raised.value.code == "CM-E401"


def test_nested_capabilities_narrow_and_reset(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.write_text("yes", encoding="utf-8")

    @cap(fs_read=[tmp_path])
    def outer() -> None:
        @cap(fs_read=[])
        def inner() -> None:
            with pytest.raises(CmError):
                fs.read_text(allowed)

        inner()
        assert fs.read_text(allowed) == "yes"

    outer()


def test_nested_scope_cannot_broaden_permissions(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.write_text("yes", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.write_text("no", encoding="utf-8")

    @cap(fs_read=[allowed], net=False, exec=False, llm=False, store=False, notify=False)
    def outer() -> None:
        @cap(fs_read=[tmp_path], net=True, exec=True, llm=True, store=True, notify=True)
        def inner() -> None:
            policy = current_caps()
            assert policy is not None
            assert policy.exec is False
            assert policy.net is False
            assert policy.llm is False
            assert policy.store is False
            assert policy.notify is False
            assert fs.read_text(allowed) == "yes"
            with pytest.raises(CmError):
                fs.read_text(outside)

        inner()
        assert current_caps() is not None and current_caps().net is False

    outer()


def test_caller_scope_narrows_module_level_declaration(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.write_text("yes", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.write_text("no", encoding="utf-8")

    @cap(fs_read=[tmp_path])
    def read(path: Path) -> str:
        return fs.read_text(path)

    @cap(fs_read=[allowed])
    def caller() -> str:
        return read(outside)

    assert read(allowed) == "yes"
    with pytest.raises(CmError) as raised:
        caller()
    assert raised.value.code == "CM-E401"


def test_nested_async_scope_cannot_broaden() -> None:
    import asyncio

    @cap(exec=False)
    async def outer() -> None:
        @cap(exec=True)
        async def inner() -> None:
            assert current_caps() is not None and current_caps().exec is False

        await inner()
        assert current_caps() is not None and current_caps().exec is False

    asyncio.run(outer())


def test_llm_stream_and_chat_history(monkeypatch: pytest.MonkeyPatch) -> None:
    from cmodel import llm

    class Provider:
        async def stream(self, messages: list[dict[str, str]], **options: object):  # type: ignore[no-untyped-def]
            for text in ("Hello", " world"):
                yield text

    monkeypatch.setattr(llm, "_provider", lambda: Provider())
    assert llm.ask("hi") == "Hello world"
    chat = Chat(model="test")
    assert chat.send("hi") == "Hello world"
    assert [message["role"] for message in chat.messages] == ["user", "assistant"]


def test_config_and_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("CMODEL_STATE_DB", str(tmp_path / "state.db"))
    monkeypatch.setenv("CMODEL_CORE_NUM_PREDICT", "99")
    from cmodel import config

    assert config.get("core.num_predict") == 99
    config.set("core.model", "synthetic")
    assert config.get("core.model") == "synthetic"
    store.set("answer", {"value": 42})
    assert store.get("answer") == {"value": 42}
    assert store.delete("answer") is True
    assert store.get("answer") is None


def test_sys_and_sandbox_probe() -> None:
    from cmodel import sandbox
    from cmodel import sys as csys

    assert csys.cpu_percent(0) >= 0
    assert csys.memory_percent() >= 0
    assert isinstance(sandbox.available(), bool)


def test_sys_telemetry_unavailable_when_proc_is_denied(monkeypatch: pytest.MonkeyPatch) -> None:
    import psutil  # type: ignore[import-untyped]

    from cmodel import sys as csys

    def denied(*args: object, **kwargs: object) -> float:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(psutil, "cpu_percent", denied)
    monkeypatch.setattr(psutil, "virtual_memory", denied)

    assert csys.cpu_percent(0) is None
    assert csys.memory_percent() is None


def test_sys_telemetry_keeps_independent_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    import psutil  # type: ignore[import-untyped]

    from cmodel import sys as csys

    def denied(*args: object, **kwargs: object) -> float:
        raise PermissionError(13, "Permission denied")

    memory_calls: list[str] = []

    def virtual_memory() -> SimpleNamespace:
        memory_calls.append("read")
        return SimpleNamespace(percent=42.5)

    monkeypatch.setattr(psutil, "cpu_percent", denied)
    monkeypatch.setattr(psutil, "virtual_memory", virtual_memory)

    assert csys.cpu_percent(0) is None
    assert csys.memory_percent() == 42.5
    assert memory_calls == ["read"]


def test_sys_telemetry_does_not_hide_unrelated_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    import psutil  # type: ignore[import-untyped]

    from cmodel import sys as csys

    def broken(*args: object, **kwargs: object) -> float:
        raise ValueError("bad telemetry")

    monkeypatch.setattr(psutil, "cpu_percent", broken)

    with pytest.raises(ValueError, match="bad telemetry"):
        csys.cpu_percent(0)


def test_status_telemetry_reports_unavailable_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    import psutil  # type: ignore[import-untyped]

    from cmodel import sys as csys
    from cmodel.util.telemetry import format_status, system_metrics

    def denied(*args: object, **kwargs: object) -> object:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(csys, "cpu_percent", lambda interval_s=None: None)
    monkeypatch.setattr(csys, "memory_percent", lambda: None)
    monkeypatch.setattr(psutil, "disk_usage", denied)
    metrics = system_metrics()
    assert metrics == {"cpu": None, "ram": None, "disk": None}
    assert format_status(metrics) == "cpu: n/a\nram: n/a\ndisk: n/a"


def test_llm_ollama_stub_full_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    from cmodel import llm
    from cmodel._llm.stub.server import StubConfig, StubOllamaServer

    server = StubOllamaServer(StubConfig(chat_chunks=("full", " stream", " response")))
    server.start_thread()
    monkeypatch.setenv("CML_OLLAMA_HOST", server.host)
    try:
        assert llm.ask("hello") == "full stream response"
        assert llm.models() == ["qwen3:1.7b"]
    finally:
        server.stop_thread()
