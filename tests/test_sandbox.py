"""Sandbox policy, Landlock probe, rlimits, and child isolation."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cmodel._sandbox import linux as sandbox_linux
from cmodel._sandbox.landlock import probe_rules
from cmodel._sandbox.linux import landlock_abi
from cmodel._sandbox.policy import (
    CapabilitySet,
    authorize_fs_read,
    authorize_fs_write,
    authorize_net,
)
from cmodel._sandbox.seccomp import available as seccomp_available
from cmodel.cli.commands.sandbox import _reported_pid
from cmodel.config import LimitsConfig
from cmodel.errors import CmError
from cmodel.runtime.executor import execute
from cmodel.runtime.protocol import Message, ScriptRequest, message
from cmodel.runtime.supervisor import Supervisor

from .conftest import run_cml


def _claim_once(path: Path, run_id: str, start: Any, results: Any) -> None:
    """Claim one run from an independent child process."""
    from cmodel.runtime.store import Store

    store = Store(path)
    start.wait()
    results.put(store.claim_run(run_id, "backup", "hash", 1000, worker_pid=os.getpid()))
    store.close()


def _require_active_landlock() -> None:
    if probe_rules()["status"] != "active":
        pytest.skip("Landlock is not active on this host")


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


@pytest.mark.kernel
@pytest.mark.skipif(not seccomp_available(), reason="libseccomp unavailable")
def test_active_seccomp_filter_blocks_ptrace() -> None:
    code = (
        "from cmodel._sandbox.seccomp import apply; assert apply() == 'active'; "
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


def test_net_capability_rejects_non_http_schemes(tmp_path: Path) -> None:
    from cmodel import net
    from cmodel.capabilities import cap

    policy = CapabilitySet.from_mapping({"net": True})
    with pytest.raises(CmError) as raised:
        authorize_net(policy, "file:///etc/passwd")
    assert raised.value.code == "CM-E402"

    @cap(net=True)
    def read_file() -> str:
        return net.get("file:///etc/passwd")

    with pytest.raises(CmError) as denied:
        read_file()
    assert denied.value.code == "CM-E402"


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


def test_exec_requires_capability_before_subprocess(tmp_path: Path) -> None:
    denied = execute(request(tmp_path, "exec.run", ["/bin/true"], CapabilitySet()))
    assert denied.error is not None
    assert denied.error["code"] == "CM-E404"
    allowed = execute(
        request(tmp_path, "exec.run", ["/bin/true"], CapabilitySet.from_mapping({"exec": True}))
    )
    assert allowed.ok is True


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


def test_sandbox_command_enforces_wall_clock_timeout(
    env: dict[str, str], config_path: Path
) -> None:
    env["CML_LIMITS_MAX_WALL_MS"] = "1000"
    started = time.monotonic()
    result = run_cml(config_path, env, "sandbox", "--", "/bin/sleep", "30", timeout=10)
    elapsed = time.monotonic() - started
    assert result.returncode == 5
    assert "timed out" in result.stderr
    assert elapsed < 5


def test_sandbox_timeout_option_terminates_group(
    env: dict[str, str], config_path: Path
) -> None:
    started = time.monotonic()
    result = run_cml(
        config_path, env, "sandbox", "--timeout", "1", "--", "/bin/sleep", "10"
    )
    assert result.returncode == 5
    assert "timed out" in result.stderr
    assert time.monotonic() - started < 4


@pytest.mark.kernel
def test_sandbox_has_minimal_environment_and_no_proc(
    env: dict[str, str], config_path: Path
) -> None:
    env["SECRET"] = "hidden"
    result = run_cml(config_path, env, "sandbox", "--", "/usr/bin/env")
    assert result.returncode == 0, result.stderr
    assert "PATH=/usr/bin:/bin" in result.stdout
    assert "SECRET" not in result.stdout
    _require_active_landlock()
    proc = run_cml(config_path, env, "sandbox", "--", "/usr/bin/cat", "/proc/self/status")
    assert proc.returncode != 0
    assert "Permission denied" in proc.stderr


def test_sandbox_env_passthrough_rejects_unsafe_names(
    env: dict[str, str], config_path: Path
) -> None:
    env["GREETING"] = "hello"
    allowed = run_cml(
        config_path, env, "sandbox", "--env", "GREETING", "--", "/usr/bin/printenv", "GREETING"
    )
    assert allowed.returncode == 0, allowed.stderr
    assert allowed.stdout.strip() == "hello"
    denied = run_cml(
        config_path, env, "sandbox", "--env", "LD_PRELOAD", "--", "/bin/true"
    )
    assert denied.returncode == 1
    assert "CML-CFG-002" in denied.stderr


@pytest.mark.kernel
def test_sandbox_allows_nested_shells_and_multiple_children(
    env: dict[str, str], config_path: Path
) -> None:
    _require_active_landlock()
    result = run_cml(
        config_path,
        env,
        "sandbox",
        "--",
        "/bin/bash",
        "-c",
        'echo start; /bin/bash -c "echo inner"; '
        'for i in 1 2 3 4 5; do /bin/true || exit 9; done; echo done=$?',
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["start", "inner", "done=0"]


@pytest.mark.kernel
def test_sandbox_allows_python_subprocesses(
    env: dict[str, str], config_path: Path
) -> None:
    _require_active_landlock()
    code = (
        "import subprocess; "
        "first = subprocess.run(['/bin/true']).returncode; "
        "second = subprocess.run(['/bin/echo', 'second'], capture_output=True, text=True); "
        "print(first, second.returncode, second.stdout.strip())"
    )
    result = run_cml(config_path, env, "sandbox", "--", "/usr/bin/python3", "-c", code)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "0 0 second"


@pytest.mark.kernel
def test_sandbox_timeout_kills_descendant_tree(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    _require_active_landlock()
    marker = tmp_path / "descendant"
    script = f"/bin/sleep 5 & child=$!; echo $child > {marker}; wait $child"
    started = time.monotonic()
    result = run_cml(
        config_path,
        env,
        "sandbox",
        "--read",
        str(tmp_path),
        "--write",
        str(tmp_path),
        "--timeout",
        "1",
        "--",
        "/bin/bash",
        "-c",
        script,
    )
    assert result.returncode == 5
    assert "timed out" in result.stderr
    assert time.monotonic() - started < 4
    child_pid = int(marker.read_text(encoding="utf-8").strip())
    assert child_pid > 0


def test_rlimits_never_apply_low_nproc_to_shared_uid() -> None:
    from cmodel._sandbox.rlimits import apply

    status = apply({"max_spawned_jobs": 4}, pid_isolated=False)
    assert status["RLIMIT_NPROC"] == "unavailable (shared uid)"
    with pytest.raises(CmError) as strict:
        apply({"max_spawned_jobs": 4}, pid_isolated=False, strict=True)
    assert strict.value.code == "CM-E709"


def test_reported_pid_falls_back_when_namespace_is_unavailable() -> None:
    def eof() -> None:
        raise EOFError

    pid_parent = SimpleNamespace(poll=lambda _: True, recv=eof)
    status_parent = SimpleNamespace(poll=lambda _: False)
    assert _reported_pid(pid_parent, 123, status_parent, 1.0) == 123


def test_rlimits_keep_address_space_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    import resource

    from cmodel._sandbox import rlimits

    applied: list[tuple[int, tuple[int, int]]] = []
    monkeypatch.setattr(
        resource, "setrlimit", lambda key, value: applied.append((key, value))
    )
    with pytest.raises(CmError):
        rlimits.apply({"max_memory_mb": 256}, pid_isolated=False, strict=True)
    status = rlimits.apply({"max_spawned_jobs": 4}, pid_isolated=True, strict=False)
    assert status["RLIMIT_NPROC"] == "deferred (non-strict)"
    assert all(key != resource.RLIMIT_NPROC for key, _ in applied)
    assert any(
        key == resource.RLIMIT_AS and value[0] >= 1024 * 1024 * 1024
        for key, value in applied
    )


@pytest.mark.kernel
def test_landlock_ruleset_reports_active_or_degraded(tmp_path: Path) -> None:
    if landlock_abi() is None:
        pytest.skip("Landlock unavailable on this host")
    status = probe_rules()
    assert status["status"] == "active" or status["status"] == "degraded"


def test_landlock_add_rule_uses_zero_flags(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import cmodel._sandbox.landlock as landlock

    calls: list[tuple[int, tuple[Any, ...]]] = []
    monkeypatch.setattr(
        landlock,
        "_syscall",
        lambda number, *args: calls.append((number, args)) or 0,
    )
    path = tmp_path / "allowed"
    path.mkdir()
    assert landlock._add_path(7, path, landlock._TRAVERSE_ACCESS, landlock._FS_MASKS[6])
    assert calls == [(landlock._ADD_RULE, (7, landlock._PATH_BENEATH, calls[0][1][2], 0))]


@pytest.mark.kernel
def test_real_landlock_denies_outside_read(tmp_path: Path) -> None:
    from cmodel._sandbox.landlock import probe_rules

    if landlock_abi() is None:
        pytest.skip("Landlock unavailable on this host")
    if probe_rules().get("status") != "active":
        pytest.skip("Landlock rules are rejected by this host")
    secret = tmp_path.parent / "landlock-secret.txt"
    secret.write_text("hidden", encoding="utf-8")
    code = (
        "from pathlib import Path\n"
        "from cmodel._sandbox.landlock import apply\n"
        "from cmodel._sandbox.linux import set_no_new_privs\n"
        "from cmodel._sandbox.policy import CapabilitySet\n"
        "set_no_new_privs()\n"
        f"status = apply(CapabilitySet(), script_dir=Path({str(tmp_path)!r}), "
        f"cwd=Path({str(tmp_path)!r}), strict=True)\n"
        "assert status['landlock'].startswith('active'), status\n"
        f"try:\n    Path({str(secret)!r}).read_text()\nexcept OSError:\n"
        "    print('denied')\nelse:\n    print('allowed')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "denied"


@pytest.mark.kernel
@pytest.mark.skipif(sys.platform != "linux", reason="Landlock is Linux-only")
def test_active_landlock_denies_native_open_bypasses(tmp_path: Path) -> None:
    import platform

    if landlock_abi() is None or probe_rules().get("status") != "active":
        pytest.skip("active Landlock rules unavailable on this host")
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    sentinel = tmp_path / "sentinel"
    sentinel.write_text("real sentinel", encoding="utf-8")
    code = (
        "import ctypes, errno, os, sys\n"
        "from pathlib import Path\n"
        "from cmodel._sandbox.landlock import apply\n"
        "from cmodel._sandbox.linux import set_no_new_privs\n"
        "from cmodel._sandbox.policy import CapabilitySet\n"
        f"sentinel = Path({str(sentinel)!r})\n"
        "assert sentinel.is_file()\n"
        "set_no_new_privs()\n"
        f"status = apply(CapabilitySet(), script_dir=Path({str(allowed)!r}), "
        f"cwd=Path({str(allowed)!r}), strict=True)\n"
        "assert status['landlock'].startswith('active'), status\n"
        "path = str(sentinel).encode()\n"
        "libc = ctypes.CDLL(None, use_errno=True)\n"
        "libc.open.argtypes = (ctypes.c_char_p, ctypes.c_int, ctypes.c_long)\n"
        "libc.open.restype = ctypes.c_int\n"
        "libc.openat.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_long)\n"
        "libc.openat.restype = ctypes.c_int\n"
        "attempts = [\n"
        "    ('os.open', lambda: os.open(sentinel, os.O_RDONLY | os.O_CLOEXEC)),\n"
        "    ('libc.open', lambda: libc.open(path, os.O_RDONLY | os.O_CLOEXEC, 0o600)),\n"
        "    ('libc.openat', lambda: libc.openat(-100, path, os.O_RDONLY | os.O_CLOEXEC, 0o600)),\n"
        "]\n"
    )
    if platform.machine() in {"x86_64", "aarch64"}:
        code += (
            "libc.syscall.argtypes = (ctypes.c_long, ctypes.c_long, ctypes.c_char_p, "
            "ctypes.c_int, ctypes.c_long)\n"
            "libc.syscall.restype = ctypes.c_long\n"
            "attempts.append(('syscall.openat', lambda: libc.syscall(257, -100, path, "
            "os.O_RDONLY | os.O_CLOEXEC, 0)))\n"
        )
    code += (
        "for name, call in attempts:\n"
        "    ctypes.set_errno(0)\n"
        "    try:\n"
        "        fd = call()\n"
        "    except OSError as exc:\n"
        "        fd = -1\n"
        "        ctypes.set_errno(exc.errno or 0)\n"
        "    code = ctypes.get_errno()\n"
        "    print(name, fd, code)\n"
        "    assert fd == -1 and code == errno.EACCES, (name, fd, code)\n"
        "    if fd >= 0:\n"
        "        os.close(fd)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "os.open -1 13" in result.stdout
    assert "libc.open -1 13" in result.stdout
    assert "libc.openat -1 13" in result.stdout
    if platform.machine() in {"x86_64", "aarch64"}:
        assert "syscall.openat -1 13" in result.stdout


def test_landlock_four_states_keep_capability_checks_authoritative(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import cmodel._sandbox.landlock as landlock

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
    import cmodel._sandbox.landlock as landlock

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


def test_landlock_rejects_hostname_policy_and_missing_abi4(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import cmodel._sandbox.landlock as landlock

    monkeypatch.setattr(landlock, "apply_seccomp", lambda: "active")
    monkeypatch.setattr(landlock, "landlock_abi", lambda: 10)
    monkeypatch.setattr(landlock, "probe_rules", lambda: {"abi": 10, "status": "active"})
    hostname = CapabilitySet.from_mapping({"net": ["example.com"]})
    with pytest.raises(CmError) as raised:
        landlock.apply(hostname, script_dir=tmp_path, cwd=tmp_path, strict=True)
    assert raised.value.code == "CM-E702"

    monkeypatch.setattr(landlock, "landlock_abi", lambda: 3)
    monkeypatch.setattr(landlock, "probe_rules", lambda: {"abi": 3, "status": "active"})
    with pytest.raises(CmError) as unsupported:
        landlock.apply(CapabilitySet(), script_dir=tmp_path, cwd=tmp_path, strict=True)
    assert unsupported.value.code == "CM-E702"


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
        from cmodel import net
        from cmodel.capabilities import cap

        url = f"http://127.0.0.1:{server.server_address[1]}/start"

        @cap(net=["127.0.0.1"])
        def fetch() -> str:
            return net.get(url)

        with pytest.raises(CmError) as denied:
            fetch()
        assert denied.value.code == "CM-E402"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)


def test_process_group_cancel_reaches_grandchild(tmp_path: Path) -> None:
    from cmodel.runtime.supervisor import _terminate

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
            try:
                fields = stat.read_text(encoding="utf-8").rsplit(")", 1)[1].split()
            except FileNotFoundError:
                return True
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


def test_terminate_does_not_signal_reaped_process(monkeypatch: pytest.MonkeyPatch) -> None:
    from cmodel.runtime.supervisor import _terminate

    process = subprocess.Popen(["/bin/true"])
    process.wait(timeout=5)
    monkeypatch.setattr(os, "getpgid", lambda pid: pytest.fail("getpgid on a reaped PID"))
    monkeypatch.setattr(os, "killpg", lambda pid, signum: pytest.fail("killpg on a reaped PID"))
    _terminate(process, signal.SIGTERM)
