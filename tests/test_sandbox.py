"""Sandbox policy, Landlock probe, rlimits, and child isolation."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cml.config import LimitsConfig
from cml.dsl import builtins
from cml.dsl.builtins import browser_mod, jobs_mod, net_mod
from cml.errors import CmError, CmlError
from cml.runtime.executor import execute
from cml.runtime.protocol import Message, ScriptRequest, message
from cml.runtime.supervisor import Supervisor
from cml.sandbox import linux as sandbox_linux
from cml.sandbox.landlock import apply as apply_landlock
from cml.sandbox.linux import landlock_abi
from cml.sandbox.policy import (
    CapabilitySet,
    authorize_fs_read,
    authorize_fs_write,
    authorize_net,
)
from cml.sandbox.seccomp import available as seccomp_available

from .conftest import run_cml


def _claim_once(path: Path, run_id: str, start: Any, results: Any) -> None:
    """Claim one run from an independent child process."""
    from cml.runtime.store import Store

    store = Store(path)
    start.wait()
    results.put(store.claim_run(run_id, "backup", "hash", 1000, worker_pid=os.getpid()))
    store.close()


def request(
    tmp_path: Path,
    operation: str,
    args: list[object],
    policy: CapabilitySet,
    *,
    limits: LimitsConfig | None = None,
    timeout: float = 5.0,
) -> ScriptRequest:
    """Build a supervisor request for the isolated temporary directory."""
    return ScriptRequest(
        id="test",
        operation=operation,
        args=args,
        policy=policy,
        limits=limits or LimitsConfig(max_wall_ms=1000, max_steps=1000),
        script_dir=str(tmp_path),
        cwd=str(tmp_path),
        timeout_s=timeout,
        landlock_mode="auto",
    )


def test_capabilities_deny_by_default() -> None:
    policy = CapabilitySet.from_mapping({})
    assert policy.fs_read == ()
    assert policy.net is False
    assert not policy.requires("exec")


def test_no_new_privs_is_set_before_sandbox_syscalls(
    env: dict[str, str], config_path: Path
) -> None:
    code = "import ctypes; print(ctypes.CDLL(None).prctl(39, 0, 0, 0, 0, 0, 0, 0))"
    result = run_cml(config_path, env, "sandbox", "--", sys.executable, "-c", code)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "1"


def test_no_new_privs_failure_is_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = SimpleNamespace(prctl=lambda *values: -1)
    monkeypatch.setattr(sandbox_linux, "CDLL", lambda *args, **kwargs: fake)
    monkeypatch.setattr(sandbox_linux, "get_errno", lambda: 1)
    with pytest.raises(CmError) as raised:
        sandbox_linux.set_no_new_privs()
    assert raised.value.code == "CM-E704"


@pytest.mark.skipif(not seccomp_available(), reason="libseccomp unavailable")
def test_active_seccomp_filter_blocks_ptrace() -> None:
    code = (
        "from cml.sandbox.seccomp import apply; assert apply() == 'active'; "
        "import ctypes, sys; "
        "libc = ctypes.CDLL(None, use_errno=True); "
        "libc.syscall(101, 0, 0, 0, 0, 0, 0, 0); "
        "sys.stdout.write('unblocked\\n')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert "unblocked" not in result.stdout
    assert result.returncode < 0


def test_filesystem_access_stays_inside_declared_roots(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed.txt"
    allowed.write_text("ok", encoding="utf-8")
    read_policy = CapabilitySet.from_mapping({"fs_read": ["./allowed.txt"]})
    assert authorize_fs_read(read_policy, "allowed.txt", tmp_path) == allowed

    write_policy = CapabilitySet.from_mapping({"fs_write": ["./out"]})
    assert authorize_fs_write(write_policy, "out/report.json", tmp_path).parent == (
        tmp_path / "out"
    )
    with pytest.raises(CmError):
        authorize_fs_write(write_policy, "../escape", tmp_path)


def test_fs_read_is_denied_before_open(tmp_path: Path) -> None:
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("hidden", encoding="utf-8")
    policy = CapabilitySet.from_mapping({"fs_read": ["./data"]})
    with pytest.raises(CmError) as outside:
        authorize_fs_read(policy, "../secret.txt", tmp_path)
    assert outside.value.code == "CM-E401"
    result = execute(request(tmp_path, "fs.read_text", [str(secret)], policy))
    assert result.error is not None
    assert result.error["code"] == "CM-E401"


def test_network_access_requires_an_allowlisted_host(tmp_path: Path) -> None:
    policy = CapabilitySet.from_mapping({"net": ["api.example.com"]})
    assert authorize_net(policy, "https://api.example.com/v1") == "api.example.com"
    with pytest.raises(CmError) as raised:
        authorize_net(policy, "https://evil.example.com")
    assert raised.value.code == "CM-E402"
    denied = execute(
        request(tmp_path, "net.get", ["http://127.0.0.1:9/"], CapabilitySet.from_mapping({}))
    )
    assert denied.error is not None
    assert denied.error["code"] == "CM-E402"


def test_step_limit_ends_execution(tmp_path: Path) -> None:
    result = execute(
        request(
            tmp_path,
            "spin",
            [],
            CapabilitySet(),
            limits=LimitsConfig(max_wall_ms=2000, max_steps=100),
        )
    )
    assert result.error is not None
    assert result.error["code"] == "CM-E601"


def test_ipc_messages_roundtrip_and_reject_unknown_types() -> None:
    outgoing = message("Progress", percent=50)
    incoming = Message.from_json(outgoing.to_json())
    assert incoming.id == outgoing.id
    assert incoming.payload == {"percent": 50}
    with pytest.raises(ValueError):
        Message.from_json('{"id":"1","type":"Bogus","ts":"now"}')


def test_supervisor_returns_results_and_enforcement_state(tmp_path: Path) -> None:
    messages: list[Message] = []
    supervisor = Supervisor(on_message=messages.append)
    result = supervisor.submit(request(tmp_path, "echo", ["hello"], CapabilitySet()))
    assert result.ok is True
    assert result.value == "hello"
    assert {item.type for item in messages} >= {"Hello", "Caps", "Result", "Done"}
    if landlock_abi() is not None:
        assert result.metrics["landlock"].startswith("active") or bool(
            result.metrics.get("degraded")
        )


def test_supervisor_denies_capabilities_in_child(tmp_path: Path) -> None:
    result = Supervisor().submit(
        request(tmp_path, "net.get", ["http://127.0.0.1:9/"], CapabilitySet())
    )
    assert result.error is not None
    assert result.error["code"] == "CM-E402"


def test_supervisor_kills_overdue_child(tmp_path: Path) -> None:
    result = Supervisor().submit(
        request(
            tmp_path,
            "spin",
            [],
            CapabilitySet(),
            limits=LimitsConfig(max_wall_ms=100_000, max_steps=100_000_000),
            timeout=0.5,
        )
    )
    assert result.error is not None
    assert result.error["code"] == "CM-E602"


def test_sandbox_command_runs_argv(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "sandbox", "--", "/bin/echo", "ok")
    assert result.returncode == 0
    assert "ok" in result.stdout
    assert "Traceback" not in result.stderr


def test_landlock_ruleset_reports_active_or_degraded(tmp_path: Path) -> None:
    if landlock_abi() is None:
        pytest.skip("Landlock unavailable on this host")
    policy = CapabilitySet.from_mapping({"fs_write": ["./out"]})
    status = apply_landlock(policy, script_dir=tmp_path, cwd=tmp_path)
    assert status["landlock"].startswith("active") or status["degraded"]


def test_landlock_four_states_keep_capability_checks_authoritative(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import cml.sandbox.landlock as landlock

    policy = CapabilitySet.from_mapping({"fs_read": ["./data"]})
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("hidden", encoding="utf-8")
    monkeypatch.setattr(landlock, "apply_seccomp", lambda: "active")

    monkeypatch.setattr(landlock, "landlock_abi", lambda: None)
    unavailable = landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path)
    assert unavailable["landlock"] == "unavailable"
    assert unavailable["degraded"] is True
    with pytest.raises(CmError) as strict_unavailable:
        landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, strict=True)
    assert strict_unavailable.value.code == "CM-E702"

    monkeypatch.setattr(landlock, "landlock_abi", lambda: 10)
    monkeypatch.setattr(
        landlock,
        "_syscall",
        lambda number, *args: -1 if number == landlock._CREATE else 0,
    )
    degraded = landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path)
    assert degraded["landlock"] == "degraded"
    assert "errno 1" in degraded["reason"]
    with pytest.raises(CmError) as strict_degraded:
        landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, strict=True)
    assert strict_degraded.value.code == "CM-E702"

    disabled = landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, mode="off")
    assert disabled["landlock"] == "disabled"
    assert disabled["degraded"] is False
    with pytest.raises(CmError) as strict_disabled:
        landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, mode="off", strict=True)
    assert strict_disabled.value.code == "CM-E701"

    with pytest.raises(CmError) as outside:
        authorize_fs_read(policy, "../secret.txt", tmp_path)
    assert outside.value.code == "CM-E401"


def test_landlock_rejected_probe_records_degraded_and_seccomp_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import cml.sandbox.landlock as landlock

    monkeypatch.setattr(landlock, "apply_seccomp", lambda: "unavailable")
    def probe() -> dict[str, object]:
        return {"abi": 6, "status": "degraded", "reason": "create errno 1"}
    policy = CapabilitySet.from_mapping({})
    status = landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, probe=probe)
    assert status["landlock"] == "degraded"
    assert status["seccomp"] == "unavailable"
    with pytest.raises(CmError) as strict:
        landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, strict=True, probe=probe)
    assert strict.value.code == "CM-E702"


def test_network_redirect_is_revalidated(tmp_path: Path) -> None:
    import http.server
    import threading

    class RedirectHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(302)
            self.send_header("Location", "http://denied.example.invalid/secret")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        context = builtins.BuiltinContext(
            policy=CapabilitySet.from_mapping({"net": ["127.0.0.1"]}),
            limits=LimitsConfig(),
            script_dir=tmp_path,
            cwd=tmp_path,
            state_db=tmp_path / "state.db",
            script_hash="test",
            config={},
            env={},
            clock=lambda: 1.0,
        )
        url = f"http://127.0.0.1:{server.server_address[1]}/start"
        with pytest.raises(CmError) as denied:
            net_mod.call("get", [url], context)
        assert denied.value.code == "CM-E402"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)


def test_browser_eval_js_requires_explicit_capability(tmp_path: Path) -> None:
    class FakeBackend:
        def call(self, name: str, args: list[object]) -> str:
            return "ok"

    def make_context(policy: CapabilitySet) -> builtins.BuiltinContext:
        return builtins.BuiltinContext(
            policy=policy,
            limits=LimitsConfig(),
            script_dir=tmp_path,
            cwd=tmp_path,
            state_db=tmp_path / "state.db",
            script_hash="test",
            config={"experiment_browser": True, "browser_backend": FakeBackend()},
            env={},
            clock=lambda: 1.0,
        )

    browser = CapabilitySet.from_mapping({"browser": True})
    with pytest.raises(CmError) as denied:
        browser_mod.call("eval_js", ["1", "return 1"], make_context(browser))
    assert denied.value.code == "CM-E406"
    allowed = CapabilitySet.from_mapping({"browser": True, "allow_js": True})
    assert browser_mod.call("eval_js", ["1", "return 1"], make_context(allowed)) == "ok"


def test_jobs_spawn_is_experimental(tmp_path: Path) -> None:
    context = builtins.BuiltinContext(
        policy=CapabilitySet(),
        limits=LimitsConfig(),
        script_dir=tmp_path,
        cwd=tmp_path,
        state_db=tmp_path / "state.db",
        script_hash="test",
        config={},
        env={},
        clock=lambda: 1.0,
    )
    with pytest.raises(CmlError) as gated:
        jobs_mod.call("spawn", ["worker", []], context)
    assert gated.value.code == "CML-E010"
    context.config["experiment_jobs"] = True
    context.job_handles["callback"] = lambda name, args: 42
    assert jobs_mod.call("spawn", ["worker", []], context) == "1"


def test_process_group_cancel_reaches_grandchild(tmp_path: Path) -> None:
    from cml.runtime.supervisor import _terminate

    pid_file = tmp_path / "grandchild.pid"
    process = subprocess.Popen(
        ["/bin/sh", "-c", f"sleep 30 & echo $! > {pid_file}; wait"],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        paused = threading.Event()
        for _ in range(100):
            if pid_file.exists() and pid_file.read_text(encoding="utf-8").strip():
                break
            paused.wait(0.01)
        child_pid = int(pid_file.read_text(encoding="utf-8").strip())
        _terminate(process, signal.SIGTERM)
        assert process.wait(timeout=2) == -signal.SIGTERM

        def child_gone() -> bool:
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                return True
            stat = Path(f"/proc/{child_pid}/stat")
            if not stat.exists():
                return True
            fields = stat.read_text(encoding="utf-8").rsplit(")", 1)[1].split()
            return bool(fields) and fields[0] == "Z"

        for _ in range(100):
            if child_gone():
                break
            paused.wait(0.01)
        else:
            pytest.fail("grandchild is still running after process-group SIGTERM")
    finally:
        if process.poll() is None:
            _terminate(process, signal.SIGKILL)
            process.wait(timeout=2)
